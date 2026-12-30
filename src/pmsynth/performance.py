"""楽譜から演奏への変換。音符列を連続量の曲線に変える層。

楽譜の情報（強弱、スラー、アーティキュレーション、フェルマータ）と
規則から、各音について次を決める:
- 息圧の包絡（アタックの速さ、アクセントの overshoot、スタッカートの短縮、
  スラー中間の息の dip、フレーズ内の強弱の移り変わり）
- ビブラート（楽器ごとの深さ、入りは遅らせる）
- 音高の寄せ（和音に合わせたセント調整。長三度は低く、短三度は高く）
- 注記による上書き（mute / flutter / vib:倍率 / gliss / fall / roll）

ここが合奏らしさの最大の難所で、規則は近似にすぎない。
数値は聴いて直す前提の初期値。
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .audio import SAMPLE_RATE, midi_to_freq
from .instruments import InstrumentSpec, breath_for_dynamic, render_sustained
from .score import Note, Part, Score, parse_annotation


@dataclass
class PerformedNote:
    instrument: str
    midi: int
    start_seconds: float
    duration_seconds: float
    dynamic: float
    dynamic_end: float
    articulations: frozenset[str] = frozenset()
    slur_from_previous: bool = False
    slur_to_next: bool = False
    cents_offset: float = 0.0
    annotations: dict = field(default_factory=dict)
    gliss_to_midi: int | None = None


def _merge_ties(notes: list[Note]) -> list[Note]:
    merged: list[Note] = []
    open_ties: dict[int, Note] = {}
    for note in sorted(notes, key=lambda n: (n.start_beat, n.midi_sounding or 0)):
        if note.tie_stop and note.midi_sounding in open_ties:
            head = open_ties[note.midi_sounding]
            head.duration_beats = (note.start_beat + note.duration_beats) - head.start_beat
            if not note.tie_start:
                del open_ties[note.midi_sounding]
            continue
        copied = Note(**{**note.__dict__})
        merged.append(copied)
        if note.tie_start:
            open_ties[note.midi_sounding] = copied
    return merged


def _intonation_cents(score: Score) -> dict[tuple[str, float, int], float]:
    """同時発音の和音に合わせた音高の寄せ（純正律寄りの近似）。

    最低音を根音とみなし、長三度は-14セント、短三度は+16セント、
    完全五度は+2セント寄せる。3音以上の和音でのみ適用する。
    """
    events = []  # (開始拍, midi, キー)
    for part in score.parts:
        for note in part.notes:
            if note.midi_sounding is not None:
                key = (part.part_id, round(note.start_beat, 6), note.midi_sounding)
                events.append((note.start_beat, note.midi_sounding, key))
    result: dict[tuple[str, float, int], float] = {}
    by_start: dict[float, list] = {}
    for start, midi, key in events:
        by_start.setdefault(round(start, 6), []).append((midi, key))
    for group in by_start.values():
        pitch_classes = {midi % 12 for midi, _ in group}
        if len(pitch_classes) < 3:
            continue
        root_pc = min(midi for midi, _ in group) % 12
        for midi, note_id in group:
            interval = (midi % 12 - root_pc) % 12
            if interval == 4:
                result[note_id] = -14.0
            elif interval == 3:
                result[note_id] = 16.0
            elif interval == 7:
                result[note_id] = 2.0
    return result


def perform_part(score: Score, part: Part) -> list[PerformedNote]:
    """1パートを演奏音符列に変換する。"""
    if part.instrument is None:
        return []
    intonation = _intonation_cents(score)
    notes = _merge_ties(part.notes)
    annotations_sorted = sorted(part.annotations, key=lambda a: a.start_beat)
    performed: list[PerformedNote] = []
    active_annotations: dict = {}
    annotation_index = 0
    for index, note in enumerate(notes):
        while (annotation_index < len(annotations_sorted)
               and annotations_sorted[annotation_index].start_beat <= note.start_beat):
            active_annotations.update(
                parse_annotation(annotations_sorted[annotation_index].text))
            annotation_index += 1
        start = score.beat_to_seconds(note.start_beat)
        end = score.beat_to_seconds(note.start_beat + note.duration_beats)
        duration = max(end - start, 0.03)
        if note.grace:
            start = max(0.0, start - 0.09)
            duration = 0.09
        if note.fermata:
            duration *= 1.5
        next_note = notes[index + 1] if index + 1 < len(notes) else None
        slur_to_next = bool(next_note and (note.slur_start or (
            performed and performed[-1].slur_to_next and not note.slur_stop)))
        performed.append(PerformedNote(
            instrument=part.instrument,
            midi=note.midi_sounding,
            start_seconds=start,
            duration_seconds=duration,
            dynamic=note.dynamic,
            dynamic_end=next_note.dynamic if next_note else note.dynamic,
            articulations=note.articulations,
            slur_from_previous=bool(performed and performed[-1].slur_to_next),
            slur_to_next=slur_to_next,
            cents_offset=intonation.get(
                (part.part_id, round(note.start_beat, 6), note.midi_sounding), 0.0),
            annotations=dict(active_annotations),
            gliss_to_midi=(next_note.midi_sounding
                           if active_annotations.get("gliss") and next_note else None),
        ))
    return performed


def _envelope(count: int, duration: float, sample_rate: int,
              note: PerformedNote, spec: InstrumentSpec) -> np.ndarray:
    """息圧の包絡。アーティキュレーションとスラーで形が変わる。"""
    t = np.arange(count) / sample_rate
    accent = "accent" in note.articulations or "marcato" in note.articulations
    staccato = "staccato" in note.articulations
    attack = spec.attack_seconds * (0.55 if accent else 1.0)
    if note.slur_from_previous:
        # スラー中間は息を止めず、少しだけ dip する
        attack_env = 0.68 + 0.32 * np.minimum(1.0, t / max(attack, 0.01))
    else:
        attack_env = np.minimum(1.0, t / max(attack, 0.01)) ** 0.7
    if accent:
        attack_env = attack_env * (1.0 + 0.3 * np.exp(-t / 0.07))
    sounding = duration * (0.55 if staccato else 1.0)
    release = 0.09 if staccato else 0.14
    release_env = np.minimum(1.0, np.maximum(
        0.0, (sounding + release - t) / release))
    if note.slur_to_next and not staccato:
        # 次の音へ息をつなぐため、終わりは落としきらない
        release_env = np.maximum(release_env, 0.68 * (t >= sounding))
        release_env = np.where(t < sounding, 1.0, release_env)
    envelope = attack_env * release_env
    if note.annotations.get("flutter"):
        envelope = envelope * (0.72 + 0.28 * np.sin(2 * np.pi * 24.0 * t))
    return envelope


def render_performed_note(spec: InstrumentSpec, note: PerformedNote,
                          sample_rate: int = SAMPLE_RATE, seed: int = 1,
                          detune_cents: float = 0.0,
                          vibrato_phase: float = 0.0,
                          gain_scale: float = 1.0) -> np.ndarray:
    """演奏音符1つを持続音として描画する（リリースの尾を含む）。"""
    tail = 0.18
    total_duration = note.duration_seconds + tail
    count = int(total_duration * sample_rate)
    t = np.arange(count) / sample_rate

    # 音高曲線: 寄せ + ビブラート + グリッサンド / フォール
    cents = np.full(count, note.cents_offset + detune_cents)
    vib_multiplier = float(note.annotations.get("vib", 1.0))
    depth = spec.vibrato_cents * vib_multiplier
    if depth > 0 and note.duration_seconds > 0.35:
        onset = np.clip((t - 0.22) / 0.35, 0.0, 1.0)
        cents = cents + depth * onset * np.sin(
            2 * np.pi * spec.vibrato_rate * t + vibrato_phase)
    midi_curve = note.midi + cents / 100.0
    if note.gliss_to_midi is not None:
        start_gliss = note.duration_seconds * 0.55
        ratio = np.clip((t - start_gliss) / max(note.duration_seconds * 0.45, 0.01),
                        0.0, 1.0)
        midi_curve = midi_curve + (note.gliss_to_midi - note.midi) * ratio
    if note.annotations.get("fall"):
        ratio = np.clip((t - note.duration_seconds * 0.7)
                        / max(note.duration_seconds * 0.3, 0.01), 0.0, 1.0)
        midi_curve = midi_curve - 3.0 * ratio
    freq_curve = 440.0 * 2.0 ** ((midi_curve - 69.0) / 12.0)

    # 息圧曲線: 強弱の移り変わり × 包絡
    dynamic_curve = np.linspace(note.dynamic, note.dynamic_end, count)
    breath_levels = np.array([breath_for_dynamic(spec, d) for d in
                              (note.dynamic, note.dynamic_end)])
    breath_curve = np.linspace(breath_levels[0], breath_levels[1], count)
    breath_curve = breath_curve * _envelope(
        count, note.duration_seconds, sample_rate, note, spec)

    signal = render_sustained(
        spec, freq_curve, breath_curve, sample_rate, seed=seed,
        mute=bool(note.annotations.get("mute")))

    # 音量は強弱から。息圧は主に明るさを決めるため、ここで分担する。
    level = float(np.mean(dynamic_curve))
    gain = spec.gain * (0.08 + 0.92 * level ** 2.2) * gain_scale
    if "accent" in note.articulations or "marcato" in note.articulations:
        gain *= 1.18
    # リリースの尾は息圧包絡で落ちているが、念のため全体にも短いフェード
    fade = np.minimum(1.0, np.maximum(0.0, (total_duration - t) / 0.05))
    return signal * gain * fade
