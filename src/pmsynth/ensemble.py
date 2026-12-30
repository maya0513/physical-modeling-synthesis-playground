"""合奏描画。複数奏者、座席配置、ホール残響、ミックス。

パートごとに楽器表の奏者数を置き、各奏者に音高・タイミング・音量の
微妙なばらつきを与える。同じ音を完璧に重ねるとオルガンのように
聴こえるためで、ばらつきの大きさは合奏らしさの要になる。
座席は前列（木管）から後列（金管・打楽器）へ、後ろほど遅延と
残響送りを増やす。残響は指数減衰する雑音から作る合成IRで、
商用IRは使わない。
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field

import numpy as np
from scipy.signal import butter, fftconvolve, sosfilt

from .audio import SAMPLE_RATE
from .instruments import INSTRUMENTS, render_percussion
from .performance import PerformedNote, perform_part, render_performed_note
from .score import Score


@dataclass
class EnsembleOptions:
    seed: int = 42
    players_scale: float = 1.0   # 奏者数の倍率。0にすると各パート1人
    hall_wet: float = 0.32       # 残響の混ぜ量
    hall_decay_seconds: float = 2.2
    detune_sd_cents: float = 4.0
    timing_sd_seconds: float = 0.006
    tail_seconds: float = 2.5


@dataclass
class RenderInfo:
    duration_seconds: float
    voices: int               # 奏者×音符の総数
    players_total: int
    render_seconds: float
    peak_before_normalize: float
    warnings: list[str] = field(default_factory=list)


def _hall_ir(sample_rate: int, decay_seconds: float, seed: int) -> np.ndarray:
    """ステレオの合成残響IR。初期反射のタップ＋指数減衰雑音。"""
    rng = np.random.default_rng(seed)
    count = int(decay_seconds * sample_rate)
    t = np.arange(count) / sample_rate
    ir = np.zeros((count, 2))
    for channel in range(2):
        noise = rng.standard_normal(count)
        # 時間とともに高域が減る近似: 区間ごとに低域通過を強める
        sos = butter(2, 3800, btype="low", fs=sample_rate, output="sos")
        noise = sosfilt(sos, noise)
        envelope = np.exp(-t / (decay_seconds / 3.2))
        envelope[:int(0.012 * sample_rate)] *= np.linspace(
            0.0, 1.0, int(0.012 * sample_rate))
        ir[:, channel] = noise * envelope
        # 初期反射
        for delay_ms, gain in ((23, 0.35), (41, 0.28), (67, 0.2), (103, 0.14)):
            index = int(delay_ms / 1000 * sample_rate) + channel * 37
            if index < count:
                ir[index, channel] += gain * (1 if channel == 0 else -0.8)
    ir /= np.max(np.abs(ir)) + 1e-9
    return ir * 0.5


def _player_count(spec_players: int, scale: float) -> int:
    if scale <= 0:
        return 1
    return max(1, int(round(spec_players * scale)))


def render_score(score: Score, options: EnsembleOptions | None = None,
                 sample_rate: int = SAMPLE_RATE) -> tuple[np.ndarray, RenderInfo]:
    """楽譜全体をステレオで描画する。戻り値は (信号, 情報)。"""
    options = options or EnsembleOptions()
    started = time.perf_counter()
    rng = np.random.default_rng(options.seed)
    total_seconds = score.duration_seconds + options.tail_seconds
    count = int(total_seconds * sample_rate)
    dry = np.zeros((count, 2))
    wet_send = np.zeros(count)
    voices = 0
    players_total = 0
    warnings: list[str] = []

    for part in score.parts:
        if part.instrument is None or part.instrument not in INSTRUMENTS:
            warnings.append(f"楽器を特定できないパートを飛ばした: {part.name}")
            continue
        spec = INSTRUMENTS[part.instrument]
        performed = perform_part(score, part)
        players = _player_count(spec.players, options.players_scale)
        players_total += players

        # 和音（同じ開始時刻の複数音）は奏者を分けて担当する
        groups: dict[float, list[PerformedNote]] = {}
        for note in performed:
            groups.setdefault(round(note.start_seconds, 6), []).append(note)

        for group in groups.values():
            for note_index, note in enumerate(group):
                if spec.core == "percussion":
                    assigned = [0]
                else:
                    assigned = [p for p in range(players)
                                if p % len(group) == note_index % len(group)]
                    if not assigned:
                        assigned = [note_index % players]
                for player in assigned:
                    voices += 1
                    detune = float(rng.normal(0, options.detune_sd_cents)) \
                        if players > 1 else 0.0
                    timing = float(rng.normal(0, options.timing_sd_seconds)) \
                        if players > 1 else 0.0
                    gain_scale = float(np.clip(rng.normal(1.0, 0.08), 0.7, 1.3))
                    seed = int(rng.integers(1, 2 ** 31 - 1))
                    if spec.core == "percussion":
                        signal = _render_percussion_note(
                            spec, note, sample_rate, seed)
                        signal = signal * spec.gain * gain_scale
                    else:
                        signal = render_performed_note(
                            spec, note, sample_rate, seed=seed,
                            detune_cents=detune,
                            vibrato_phase=float(rng.uniform(0, 2 * np.pi)),
                            gain_scale=gain_scale / np.sqrt(len(assigned)))
                    pan = float(np.clip(
                        spec.pan + (player - (players - 1) / 2) * 0.05, -0.85, 0.85))
                    left = np.sqrt((1 - pan) / 2)
                    right = np.sqrt((1 + pan) / 2)
                    row_delay = spec.row * 0.004
                    start_index = int((note.start_seconds + timing + row_delay)
                                      * sample_rate)
                    if start_index < 0:
                        signal = signal[-start_index:]
                        start_index = 0
                    end_index = min(count, start_index + signal.size)
                    if end_index <= start_index:
                        continue
                    segment = signal[:end_index - start_index]
                    dry[start_index:end_index, 0] += segment * left
                    dry[start_index:end_index, 1] += segment * right
                    wet_send[start_index:end_index] += segment * (
                        0.35 + 0.18 * spec.row)

    ir = _hall_ir(sample_rate, options.hall_decay_seconds, options.seed)
    wet = np.column_stack([
        fftconvolve(wet_send, ir[:, 0])[:count],
        fftconvolve(wet_send, ir[:, 1])[:count],
    ])
    # 残響の音量を乾いた音に対してそろえる
    dry_rms = np.sqrt(np.mean(dry ** 2)) + 1e-12
    wet_rms = np.sqrt(np.mean(wet ** 2)) + 1e-12
    mix = dry + wet * (options.hall_wet * dry_rms / wet_rms)
    peak = float(np.max(np.abs(mix))) if mix.size else 0.0
    info = RenderInfo(
        duration_seconds=total_seconds,
        voices=voices,
        players_total=players_total,
        render_seconds=time.perf_counter() - started,
        peak_before_normalize=peak,
        warnings=warnings,
    )
    return mix, info


def _render_percussion_note(spec, note: PerformedNote, sample_rate: int,
                            seed: int) -> np.ndarray:
    velocity = float(np.clip(note.dynamic, 0.05, 1.0))
    if "accent" in note.articulations or "marcato" in note.articulations:
        velocity = min(1.0, velocity * 1.25)
    kind = spec.perc_kind
    decay = {"cymbals": 3.2, "timpani": 2.2, "chimes": 3.0, "triangle": 2.5,
             "glockenspiel": 1.8, "vibraphone": 2.2}.get(kind, 0.8)
    duration = max(note.duration_seconds, decay)
    if note.annotations.get("roll"):
        # ロール: 細かい打撃の列として描く
        hits = max(2, int(note.duration_seconds * 13))
        total = int((note.duration_seconds + decay * 0.5) * sample_rate)
        signal = np.zeros(total)
        for hit in range(hits):
            one = render_percussion(spec, note.midi, decay, velocity,
                                    sample_rate, seed=seed + hit)
            start = int(hit / 13 * sample_rate)
            end = min(total, start + one.size)
            signal[start:end] += one[:end - start] * 0.55
        return signal
    return render_percussion(spec, note.midi, duration, velocity,
                             sample_rate, seed=seed)
