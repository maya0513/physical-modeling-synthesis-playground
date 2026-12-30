"""楽譜を、人の演奏に近い形へ変える層。

楽譜には音の高さと長さと強弱記号しか書かれていない。実際の演奏では、
奏者はフレーズの山に向けて息を増やし、音の変わり目で舌を使い、
長い音ではビブラートをかけ、和音に合わせて音程を寄せ、
息が続く範囲でブレスを取る。ここではその判断を規則で作る。

音は1音ずつ切り離して作らず、フレーズを通して管の状態を持ち越す。
スラーでつながった音は息を止めずに移り、舌を使う音でも
管の中の波は残ったまま次の音が始まる。

出典の考え方:
- McIntyre, Schumacher & Woodhouse (1983) の管楽器の震えの枠組み
- 演奏表現の研究で知られる、フレーズの山、長い音の強調、
  拍の重み、音程の寄せ合いといった傾向

数値は聴いて直す前提の初期値で、特定の奏者の実測ではない。
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from scipy.signal import butter, sosfilt

from .audio import SAMPLE_RATE
from .instruments import InstrumentSpec, render_sustained
from .score import Note, Part, Score, parse_annotation


@dataclass
class PerformedNote:
    instrument: str
    midi: int
    start_seconds: float
    duration_seconds: float
    dynamic: float
    dynamic_end: float
    role: str = "harmony"
    articulations: frozenset[str] = frozenset()
    slur_from_previous: bool = False
    slur_to_next: bool = False
    cents_offset: float = 0.0
    annotations: dict = field(default_factory=dict)
    gliss_to_midi: int | None = None
    start_beat: float = 0.0
    duration_beats: float = 1.0
    phrase_id: int = 0
    phrase_position: float = 0.0   # フレーズの中で0..1のどこか
    breath_before: bool = False    # この音の前にブレスを取るか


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
    """和音に合わせて音程を寄せる。

    同時に鳴っている音から和音の根音を推し量り、長三度は少し低く、
    短三度は少し高く、完全五度はわずかに高く寄せる。平均律のままでは
    和音が濁って聴こえるためで、奏者が耳で合わせる動きの近似。
    """
    events = []
    for part in score.parts:
        for note in part.notes:
            if note.midi_sounding is not None:
                events.append((note.start_beat,
                               note.start_beat + note.duration_beats,
                               note.midi_sounding,
                               (part.part_id, round(note.start_beat, 6),
                                note.midi_sounding)))
    result: dict[tuple[str, float, int], float] = {}
    # 三和音・七の和音の形。根音の候補を、合う音の多さで選ぶ。
    chord_shapes = [
        {0: 0.0, 4: -14.0, 7: 2.0, 11: -12.0},    # 長調
        {0: 0.0, 3: 16.0, 7: 2.0, 10: 14.0},      # 短調
        {0: 0.0, 4: -14.0, 7: 2.0, 10: 14.0},     # 属七
        {0: 0.0, 3: 16.0, 6: -18.0, 10: 14.0},    # 半減七
    ]
    for start, _end, midi, key in events:
        active = [m for s, e, m, _k in events if s <= start < e]
        pitch_classes = {m % 12 for m in active}
        if len(pitch_classes) < 3:
            continue
        bass_pc = min(active) % 12
        best = None
        for root_pc in pitch_classes:
            for shape in chord_shapes:
                matched = sum(1 for pc in pitch_classes
                              if (pc - root_pc) % 12 in shape)
                score_value = matched * 2 + (2 if root_pc == bass_pc else 0)
                if best is None or score_value > best[0]:
                    best = (score_value, root_pc, shape)
        if best is None:
            continue
        _score_value, root_pc, shape = best
        interval = (midi % 12 - root_pc) % 12
        if interval in shape:
            # 根音そのものは寄せず、他の音を根音に合わせる
            result[key] = shape[interval] * 0.85
    return result


def _phrase_groups(notes: list[Note]) -> list[list[int]]:
    """休符とスラーでフレーズに分ける。戻り値は音符番号の組。"""
    groups: list[list[int]] = []
    current: list[int] = []
    for index, note in enumerate(notes):
        if current:
            previous = notes[current[-1]]
            gap = note.start_beat - (previous.start_beat
                                     + previous.duration_beats)
            # 和音の同時発音は同じフレーズに含める
            if gap > 0.75 and note.start_beat > previous.start_beat:
                groups.append(current)
                current = []
        current.append(index)
    if current:
        groups.append(current)
    return groups


def _shared_timing_offset(score: Score, beat: float) -> float:
    """全パート共通の時間の流れ。

    フレーズの中ほどでわずかに前に進み、終わりで戻る。
    最後の数拍は少し遅くなる。全パートに同じずれを与えるので、
    合奏がばらばらにならずに呼吸する。
    """
    phrase_beats = 8.0
    phase = (beat % phrase_beats) / phrase_beats
    offset = -0.028 * np.sin(np.pi * phase)
    remaining = score.total_beats - beat
    if remaining < 4.0:
        offset += 0.10 * ((4.0 - max(remaining, 0.0)) / 4.0) ** 2
    return float(offset)


def perform_part(score: Score, part: Part,
                 role: str = "harmony") -> list[PerformedNote]:
    """1パートを演奏音符列に変換する。roleはパートの役割。"""
    if part.instrument is None:
        return []
    intonation = _intonation_cents(score)
    notes = [n for n in _merge_ties(part.notes) if n.midi_sounding is not None]
    annotations_sorted = sorted(part.annotations, key=lambda a: a.start_beat)

    # フレーズの形: 山に向けて少し増え、終わりに向けて少し引く。
    # 旋律ほど形をはっきり付け、持続和音は控えめにする。
    arch_strength = {"melody": 0.10, "counter": 0.08, "bass": 0.05,
                     "rhythm": 0.03, "hit": 0.04, "harmony": 0.045}.get(
                         role, 0.05)
    shaped_dynamic = [note.dynamic for note in notes]
    phrase_of = [0] * len(notes)
    position_of = [0.0] * len(notes)
    breath_before = [False] * len(notes)
    for phrase_id, group in enumerate(_phrase_groups(notes)):
        starts = [notes[i].start_beat for i in group]
        ends = [notes[i].start_beat + notes[i].duration_beats for i in group]
        span = max(max(ends) - min(starts), 0.01)
        breath_before[group[0]] = phrase_id > 0
        for index in group:
            note = notes[index]
            position = (note.start_beat - min(starts)) / span
            position_of[index] = float(np.clip(position, 0.0, 1.0))
            phrase_of[index] = phrase_id
            arch = np.sin(np.pi * np.clip(position, 0.0, 1.0)) ** 1.3
            shaped = note.dynamic * (1.0 + arch_strength * (arch - 0.45))
            # 長い音は少し重く、短い音は少し軽く
            shaped *= 1.0 + 0.035 * np.clip(
                np.log2(max(note.duration_beats, 0.125)), -2, 2)
            # 小節の頭は少し重く
            if abs(note.start_beat % 4.0) < 1e-6:
                shaped *= 1.03
            elif abs(note.start_beat % 2.0) < 1e-6:
                shaped *= 1.015
            shaped_dynamic[index] = float(np.clip(shaped, 0.05, 1.0))

    performed: list[PerformedNote] = []
    active_annotations: dict = {}
    one_shot_annotations: dict = {}
    one_shot_beat = -1.0
    annotation_index = 0
    for index, note in enumerate(notes):
        while (annotation_index < len(annotations_sorted)
               and annotations_sorted[annotation_index].start_beat <= note.start_beat):
            parsed = parse_annotation(
                annotations_sorted[annotation_index].text)
            # fallやglissなどは、その音だけに効く。muteやflutterは続く。
            for key, value in parsed.items():
                if key in ("fall", "gliss", "choke", "dampen", "open"):
                    one_shot_annotations[key] = value
                    one_shot_beat = annotations_sorted[
                        annotation_index].start_beat
                else:
                    active_annotations[key] = value
            annotation_index += 1
        start = score.beat_to_seconds(note.start_beat) \
            + _shared_timing_offset(score, note.start_beat)
        end = score.beat_to_seconds(note.start_beat + note.duration_beats) \
            + _shared_timing_offset(
                score, note.start_beat + note.duration_beats)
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
            dynamic=shaped_dynamic[index],
            dynamic_end=(shaped_dynamic[index + 1]
                         if index + 1 < len(notes) else shaped_dynamic[index]),
            role=role,
            articulations=note.articulations,
            slur_from_previous=bool(performed and performed[-1].slur_to_next),
            slur_to_next=slur_to_next,
            cents_offset=intonation.get(
                (part.part_id, round(note.start_beat, 6), note.midi_sounding), 0.0),
            annotations={**active_annotations,
                         **(one_shot_annotations
                            if abs(one_shot_beat - note.start_beat) < 1e-6
                            else {})},
            gliss_to_midi=(next_note.midi_sounding
                           if one_shot_annotations.get("gliss")
                           and abs(one_shot_beat - note.start_beat) < 1e-6
                           and next_note else None),
            start_beat=note.start_beat,
            duration_beats=note.duration_beats,
            phrase_id=phrase_of[index],
            phrase_position=position_of[index],
            breath_before=breath_before[index],
        ))
    return performed


def _slow_fluctuation(count: int, sample_rate: int, seed: int,
                      sd: float, interval: float = 0.25) -> np.ndarray:
    """ゆっくりしたランダムな揺らぎ。音程の寄りや息のむらに使う。"""
    rng = np.random.default_rng(seed)
    points = max(2, int(count / (interval * sample_rate)) + 2)
    values = rng.normal(0.0, sd, points)
    return np.interp(np.arange(count),
                     np.linspace(0, count, points), values)


def _smoothstep(x: np.ndarray) -> np.ndarray:
    x = np.clip(x, 0.0, 1.0)
    return x * x * (3.0 - 2.0 * x)


def render_performed_phrase(spec: InstrumentSpec, notes: list[PerformedNote],
                            sample_rate: int = SAMPLE_RATE, seed: int = 1,
                            detune_cents: float = 0.0,
                            vibrato_phase: float = 0.0,
                            gain_scale: float = 1.0,
                            vibrato_rate_scale: float = 1.0,
                            vibrato_depth_scale: float = 1.0,
                            vibrato_onset: float = 0.22,
                            noise_scale: float = 1.0,
                            tone_scale: float = 1.0) -> np.ndarray:
    """フレーズを通して描く。管の状態を音の変わり目で持ち越す。

    notesの最初の音の開始時刻を0として描く。音の間に休みがある場合は
    息を止めて、次の音で舌を使って入り直す。
    """
    if not notes:
        return np.zeros(0)
    notes = sorted(notes, key=lambda n: n.start_seconds)
    origin = notes[0].start_seconds
    tail = 0.22
    total_duration = max(n.start_seconds - origin + n.duration_seconds
                         for n in notes) + tail
    count = int(total_duration * sample_rate)
    t = np.arange(count) / sample_rate

    freq_curve = np.full(count, 440.0)
    breath_curve = np.zeros(count)
    dynamic_curve = np.zeros(count)
    gain_curve = np.zeros(count)
    envelope_curve = np.zeros(count)
    vibrato_curve = np.zeros(count)
    tongue_events: list[tuple[float, float]] = []  # (時刻, 強さ)

    for index, note in enumerate(notes):
        start = note.start_seconds - origin
        duration = note.duration_seconds
        start_i = max(0, int(start * sample_rate))
        end_i = min(count, int((start + duration + tail) * sample_rate))
        if end_i <= start_i:
            continue
        local_t = t[start_i:end_i] - start
        accent = "accent" in note.articulations \
            or "marcato" in note.articulations
        staccato = "staccato" in note.articulations
        tenuto = "tenuto" in note.articulations

        # 強弱は次の音へ向けてなだらかに移る
        dyn = np.linspace(note.dynamic, note.dynamic_end, end_i - start_i)
        dynamic_curve[start_i:end_i] = np.maximum(
            dynamic_curve[start_i:end_i], dyn)

        # 息の包絡。舌を使うか、スラーでつなぐかで入り方を変える。
        attack = spec.attack_seconds * (0.55 if accent else 1.0) \
            * (1.35 - 0.6 * note.dynamic)
        if note.slur_from_previous and index > 0:
            # 息は止めず、音の変わり目で少しだけ落とす
            envelope = 0.74 + 0.26 * _smoothstep(local_t / 0.045)
        else:
            envelope = _smoothstep(local_t / max(attack, 0.008))
            if spec.core in ("reed", "lip"):
                envelope = envelope * (1.0 + 0.14 * np.exp(-local_t / 0.045))
            tongue_events.append((start, note.dynamic))
        if accent:
            envelope = envelope * (1.0 + 0.34 * np.exp(-local_t / 0.07))
        # 音の終わり方。スタッカートは短く切り、スラーは次へ渡す。
        staccato_ratio = {"rhythm": 0.42, "hit": 0.42, "bass": 0.5}.get(
            note.role, 0.55)
        sounding = duration * (staccato_ratio if staccato else 1.0)
        if tenuto:
            sounding = duration * 1.02
        release = 0.055 if staccato else 0.13
        release_env = np.clip((sounding + release - local_t) / release,
                              0.0, 1.0)
        release_env = _smoothstep(release_env)
        if note.slur_to_next and not staccato:
            release_env = np.where(local_t < sounding, 1.0,
                                   np.maximum(release_env, 0.74))
        envelope = envelope * release_env
        if note.annotations.get("flutter"):
            envelope = envelope * (0.70 + 0.30 * np.sin(2 * np.pi * 24.0 * local_t))

        breath_levels = spec.breath_pp + (spec.breath_ff - spec.breath_pp) \
            * np.clip(dyn, 0.0, 1.0) ** 0.8
        breath_curve[start_i:end_i] = np.maximum(
            breath_curve[start_i:end_i], breath_levels * envelope)

        # 音の高さ。寄せ、微細な寄り、ビブラート、スラーでの移り。
        # 和音への寄せは、吹き始めてから耳で合わせて進む
        cents = note.cents_offset * _smoothstep((local_t - 0.05) / 0.30) \
            + detune_cents
        depth = spec.vibrato_cents * float(note.annotations.get("vib", 1.0)) \
            * vibrato_depth_scale
        if depth > 0:
            onset = _smoothstep((local_t - vibrato_onset) / 0.38)
            # ビブラートは音が長いほど深くなり、フレーズの後半で少し増す
            depth_curve = depth * onset * (0.75 + 0.45 * note.phrase_position)
            rate = {"flute": 5.2, "piccolo": 5.4, "oboe": 5.6,
                    "bassoon": 5.0, "soprano_sax": 5.4, "alto_sax": 5.2,
                    "tenor_sax": 5.0, "baritone_sax": 4.8,
                    "trumpet": 5.4, "horn": 4.9, "trombone": 4.9,
                    "euphonium": 5.1}.get(spec.key, spec.vibrato_rate)
            wave = np.sin(2 * np.pi * rate * vibrato_rate_scale
                          * t[start_i:end_i] + vibrato_phase)
            cents = cents + depth_curve * wave
            vibrato_curve[start_i:end_i] = onset * wave
        midi_curve = note.midi + cents / 100.0
        if note.slur_from_previous and index > 0:
            previous_midi = notes[index - 1].midi
            glide = _smoothstep(local_t / 0.05)
            midi_curve = previous_midi + (midi_curve - previous_midi) * glide
        if note.gliss_to_midi is not None:
            ratio = _smoothstep((local_t - duration * 0.5)
                                / max(duration * 0.5, 0.01))
            midi_curve = midi_curve + (note.gliss_to_midi - note.midi) * ratio
        if note.annotations.get("fall"):
            ratio = _smoothstep((local_t - duration * 0.65)
                                / max(duration * 0.35, 0.01))
            midi_curve = midi_curve - 3.0 * ratio
        freq_curve[start_i:end_i] = 440.0 * 2.0 ** ((midi_curve - 69.0) / 12.0)

        gain = spec.gain * (0.04 + 0.96 * dyn ** 2.8)
        if accent:
            gain = gain * (1.0 + 0.20 * np.exp(-local_t / 0.09))
        gain_curve[start_i:end_i] = np.maximum(
            gain_curve[start_i:end_i], gain)
        envelope_curve[start_i:end_i] = np.maximum(
            envelope_curve[start_i:end_i], np.clip(envelope, 0.0, 1.15))

    # 休みの間は息を止める。ただし管の中の波は少し残る。
    sounding_mask = breath_curve > 0.002
    if not np.all(sounding_mask):
        # 最初の音より前と、長い休みの間は周波数を直前の値に保つ
        last = 440.0
        for i in range(count):
            if sounding_mask[i]:
                last = freq_curve[i]
            else:
                freq_curve[i] = last

    # 完全に一定の音程と息は機械的に聴こえるため、ゆっくり揺らす
    cents_wander = _slow_fluctuation(count, sample_rate, seed * 31 + 7, 2.2)
    freq_curve = freq_curve * 2.0 ** (cents_wander / 1200.0)
    breath_curve = breath_curve * (
        1.0 + _slow_fluctuation(count, sample_rate, seed * 17 + 3, 0.028))
    # ビブラートは音高だけでなく息にも入る。フルートでは特に大きい。
    vibrato_breath = {"jet": 0.085, "reed": 0.030, "lip": 0.028}[spec.core]
    breath_curve = breath_curve * (1.0 + vibrato_breath * vibrato_curve)

    level = float(np.mean(dynamic_curve[dynamic_curve > 0])) \
        if np.any(dynamic_curve > 0) else 0.5
    brightness = np.clip(dynamic_curve * tone_scale
                         + 0.045 * vibrato_curve, 0.0, 1.0)
    signal = render_sustained(
        spec, freq_curve, breath_curve, sample_rate, seed=seed,
        mute=any(n.annotations.get("mute") for n in notes),
        noise_scale=min(noise_scale * (0.6 + 0.7 * level), 1.2),
        brightness=brightness)
    signal = signal * gain_curve * envelope_curve * gain_scale

    # 息の雑音と、舌やキーの小さな音。音の入りと強弱に付いてくる。
    rng = np.random.default_rng(seed + 555)
    noise = rng.standard_normal(count)
    band = {"reed": (900, 5200), "lip": (700, 4200), "jet": (1400, 7800)}.get(
        spec.core, (900, 5200))
    breath_noise = sosfilt(
        butter(2, band, btype="band", fs=sample_rate, output="sos"), noise)
    breath_noise = breath_noise / (np.sqrt(np.mean(breath_noise ** 2)) + 1e-9)
    muted = any(n.annotations.get("mute") for n in notes)
    signal = signal + breath_noise * breath_curve \
        * (0.030 if spec.core == "jet" else 0.015) * noise_scale \
        * (0.35 if muted else 1.0)
    for event_time, event_dynamic in tongue_events:
        start_i = int(event_time * sample_rate)
        length = int(0.018 * sample_rate)
        if start_i >= count:
            continue
        end_i = min(count, start_i + length)
        click = rng.standard_normal(end_i - start_i)
        click = sosfilt(butter(2, [1200, 6500], btype="band",
                               fs=sample_rate, output="sos"), click)
        envelope = np.exp(-np.arange(end_i - start_i)
                          / (0.004 * sample_rate))
        signal[start_i:end_i] += click * envelope * 0.026 * event_dynamic
    fade = np.minimum(1.0, np.maximum(0.0, (total_duration - t) / 0.05))
    return signal * fade


def render_performed_note(spec: InstrumentSpec, note: PerformedNote,
                          sample_rate: int = SAMPLE_RATE, seed: int = 1,
                          detune_cents: float = 0.0,
                          vibrato_phase: float = 0.0,
                          gain_scale: float = 1.0,
                          vibrato_rate_scale: float = 1.0,
                          vibrato_depth_scale: float = 1.0,
                          vibrato_onset: float = 0.22,
                          noise_scale: float = 1.0,
                          tone_scale: float = 1.0) -> np.ndarray:
    """演奏音符1つを描画する（リリースの尾を含む）。"""
    return render_performed_phrase(
        spec, [note], sample_rate, seed=seed, detune_cents=detune_cents,
        vibrato_phase=vibrato_phase, gain_scale=gain_scale,
        vibrato_rate_scale=vibrato_rate_scale,
        vibrato_depth_scale=vibrato_depth_scale,
        vibrato_onset=vibrato_onset, noise_scale=noise_scale,
        tone_scale=tone_scale)
