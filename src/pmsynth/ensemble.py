"""合奏描画。役割ベースのバランス、複数奏者、座席配置、ホール残響。

2026-12-31のフィードバック（「いろんな楽器が合わさってひとつの
いいものを作ってる感が無い」「楽器単体は機械音声感が強い」）を受けて、
全パートを同じ重さで鳴らす形から、役割で重さを付ける形に変えた。

役割は旋律・対旋律・低音・リズム・合いの手・持続和音の6種。
楽譜の words 注記 "role:melody" 等で指定でき、無ければ楽器から推定する。
役割ごとにゲイン、残響送り、タイミングのばらつき、定位の寄せを変える。
旋律は前に出し、内声（持続和音）は下げ、リズムと低音は土台として立てる。

奏者は音ごとに別人になるのではなく、パートごとに固定のプロファイル
（音高の癖、タイミングの癖、ビブラートの速さと深さ、息の雑音量）を
持つ。同じ奏者が続けて吹いている一貫性が、溶け合いの要になる。
楽器ごとの立ち上がり遅延（onset_seconds）は開始時刻を前倒しして補償し、
アタックが揃うようにする。残響は旋律ほど送りを減らし、濁りを避ける。
最後に弱いバス飽和でピークを丸め、塊としてのまとまりを作る。
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field

import numpy as np
from scipy.signal import butter, fftconvolve, sosfilt

from .audio import SAMPLE_RATE
from .instruments import INSTRUMENTS, render_guitar, render_percussion
from .performance import (PerformedNote, perform_part,
                          render_performed_note, render_performed_phrase)
from .score import Part, Score, parse_annotation


@dataclass(frozen=True)
class RoleSetting:
    label_ja: str
    gain: float        # 役割ゲイン（線形）
    wet: float         # 残響送りの倍率
    timing_sd: float   # タイミングばらつきの標準偏差（秒）
    pan_scale: float   # 定位を中央へ寄せる倍率


ROLES: dict[str, RoleSetting] = {
    "melody": RoleSetting("旋律", gain=1.22, wet=0.4, timing_sd=0.004,
                          pan_scale=0.35),
    "counter": RoleSetting("対旋律", gain=1.14, wet=0.65, timing_sd=0.005,
                           pan_scale=0.7),
    "bass": RoleSetting("低音", gain=1.2, wet=0.55, timing_sd=0.003,
                        pan_scale=0.5),
    "rhythm": RoleSetting("リズム", gain=1.45, wet=0.45, timing_sd=0.0025,
                          pan_scale=0.8),
    "hit": RoleSetting("合いの手", gain=1.25, wet=0.7, timing_sd=0.003,
                       pan_scale=0.9),
    "harmony": RoleSetting("持続和音", gain=0.84, wet=1.0, timing_sd=0.007,
                           pan_scale=1.0),
}

_BASS_INSTRUMENTS = {"tuba", "bass_clarinet", "baritone_sax", "bassoon",
                     "timpani"}
_RHYTHM_INSTRUMENTS = {"snare_drum", "bass_drum", "hi_hat", "ride_cymbal",
                       "tambourine", "triangle"}


def part_role(part: Part) -> str:
    """パートの役割。注記 role:xxx が最優先、無ければ楽器から推定する。"""
    for annotation in part.annotations:
        role = parse_annotation(annotation.text).get("role")
        if isinstance(role, str) and role in ROLES:
            return role
    if part.instrument in _RHYTHM_INSTRUMENTS:
        return "rhythm"
    if part.instrument in _BASS_INSTRUMENTS:
        return "bass"
    if part.instrument == "cymbals":
        return "hit"
    return "harmony"


def _part_players_override(part: Part) -> int | None:
    """注記 players:N による奏者数の上書き。Solo表記は1人。"""
    for annotation in part.annotations:
        players = parse_annotation(annotation.text).get("players")
        if isinstance(players, float) and players >= 1:
            return int(players)
    if "solo" in part.name.lower():
        return 1
    return None


@dataclass
class EnsembleOptions:
    seed: int = 42
    players_scale: float = 1.0   # 奏者数の倍率。0にすると各パート1人
    hall_wet: float = 0.22       # 残響の混ぜ量（旧0.32は濁りが強かった）
    hall_decay_seconds: float = 1.9
    detune_sd_cents: float = 4.0
    timing_scale: float = 1.0    # 役割ごとのタイミングばらつきへの倍率
    role_balance: bool = True    # Falseで旧来の均一バランス（比較用）
    bus_saturation: float = 2.5  # バス飽和の閾値。0で無効
    collect_stems: bool = False  # パートごとの乾いた音を集める（測定用）
    tail_seconds: float = 2.5


@dataclass
class RenderInfo:
    duration_seconds: float
    voices: int               # 奏者×音符の総数
    players_total: int
    render_seconds: float
    peak_before_normalize: float
    dry_rms: float = 0.0
    reverb_ratio: float = 0.0  # 残響成分RMS / 乾いた音RMS
    part_roles: dict[str, str] = field(default_factory=dict)
    stems: dict[str, np.ndarray] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)


@dataclass
class _PlayerProfile:
    detune_cents: float
    timing_seconds: float
    gain: float
    vibrato_phase: float
    vibrato_rate_scale: float
    vibrato_depth_scale: float
    vibrato_onset: float
    noise_scale: float
    tone_scale: float = 1.0


def _player_profiles(rng: np.random.Generator, players: int,
                     options: EnsembleOptions,
                     timing_sd: float) -> list[_PlayerProfile]:
    """奏者ごとの固定プロファイル。音ごとに別人にならないための一貫性。"""
    profiles = []
    for _ in range(players):
        profiles.append(_PlayerProfile(
            detune_cents=float(rng.normal(0, options.detune_sd_cents))
            if players > 1 else 0.0,
            timing_seconds=float(rng.normal(0, timing_sd))
            if players > 1 else 0.0,
            gain=float(np.clip(rng.normal(1.0, 0.08), 0.7, 1.3)),
            vibrato_phase=float(rng.uniform(0, 2 * np.pi)),
            vibrato_rate_scale=float(np.clip(rng.normal(1.0, 0.08), 0.8, 1.2)),
            vibrato_depth_scale=float(np.clip(rng.normal(1.0, 0.25), 0.5, 1.6)),
            vibrato_onset=float(np.clip(rng.normal(0.24, 0.07), 0.1, 0.45)),
            noise_scale=float(np.clip(rng.normal(1.0, 0.3), 0.4, 1.8)),
            tone_scale=float(np.clip(rng.normal(1.0, 0.10), 0.78, 1.22)),
        ))
    return profiles


def _hall_ir(sample_rate: int, decay_seconds: float, seed: int) -> np.ndarray:
    """ホールの響き。壁や床からの早い反射と、遅れて残る響き。

    低い音は長く残り、高い音は壁や客席に吸われて早く消える。
    左右で反射の時刻を少しずらすことで、広がりが出る。
    """
    rng = np.random.default_rng(seed)
    count = int(decay_seconds * sample_rate)
    t = np.arange(count) / sample_rate
    ir = np.zeros((count, 2))
    bands = [(40, 320, 1.15, 0.85), (320, 1400, 1.0, 0.62),
             (1400, 4200, 0.72, 0.42), (4200, 11000, 0.38, 0.24)]
    for channel in range(2):
        total = np.zeros(count)
        for low, high, level, decay_scale in bands:
            noise = rng.standard_normal(count)
            sos = butter(2, [low, high], btype="band", fs=sample_rate,
                         output="sos")
            band = sosfilt(sos, noise)
            band = band / (np.sqrt(np.mean(band ** 2)) + 1e-9)
            envelope = np.exp(-t / (decay_seconds * decay_scale / 3.0))
            total += band * envelope * level
        # 直接音の後に壁・床・天井から返ってくる早い反射
        predelay = int(0.014 * sample_rate)
        total[:predelay] *= np.linspace(0.0, 1.0, predelay)
        for delay_ms, gain in ((19, 0.42), (31, 0.34), (47, 0.27),
                               (71, 0.20), (103, 0.15), (149, 0.10)):
            index = int(delay_ms / 1000 * sample_rate) + channel * 53
            if index < count:
                total[index] += gain * (1 if channel == 0 else -0.82)
                # 反射は少し鈍る
                width = int(0.0012 * sample_rate)
                total[index:index + width] += gain * 0.35 * np.exp(
                    -np.arange(width) / (0.0004 * sample_rate))
        ir[:, channel] = total
    ir /= np.max(np.abs(ir)) + 1e-9
    return ir * 0.5


def _player_count(spec_players: int, scale: float) -> int:
    if scale <= 0:
        return 1
    return max(1, int(round(spec_players * scale)))


def _bus_saturate(mix: np.ndarray, threshold: float) -> np.ndarray:
    """弱いバス飽和。ピークだけを丸めて塊のまとまりを作る。"""
    if threshold <= 0:
        return mix
    return threshold * np.tanh(mix / threshold)


def render_score(score: Score, options: EnsembleOptions | None = None,
                 sample_rate: int = SAMPLE_RATE) -> tuple[np.ndarray, RenderInfo]:
    """楽譜全体をステレオで描画する。戻り値は (信号, 情報)。"""
    options = options or EnsembleOptions()
    started = time.perf_counter()
    rng = np.random.default_rng(options.seed)
    total_seconds = score.duration_seconds + options.tail_seconds
    count = int(total_seconds * sample_rate)
    dry = np.zeros((count, 2))
    wet_send = np.zeros((count, 2))
    voices = 0
    players_total = 0
    warnings: list[str] = []
    part_roles: dict[str, str] = {}
    stems: dict[str, np.ndarray] = {}

    def place(signal, start_seconds, pan, wet_scale, stem):
        """1つの音を座席の位置に置き、残響への送りも足す。"""
        left = np.sqrt((1 - pan) / 2)
        right = np.sqrt((1 + pan) / 2)
        start_index = int(start_seconds * sample_rate)
        if start_index < 0:
            signal = signal[-start_index:]
            start_index = 0
        end_index = min(count, start_index + signal.size)
        if end_index <= start_index:
            return
        segment = signal[:end_index - start_index]
        dry[start_index:end_index, 0] += segment * left
        dry[start_index:end_index, 1] += segment * right
        wet_send[start_index:end_index, 0] += segment * left * wet_scale
        wet_send[start_index:end_index, 1] += segment * right * wet_scale
        if stem is not None:
            stem[start_index:end_index, 0] += segment * left
            stem[start_index:end_index, 1] += segment * right

    for part in score.parts:
        if part.instrument is None or part.instrument not in INSTRUMENTS:
            warnings.append(f"楽器を特定できないパートを飛ばした: {part.name}")
            continue
        spec = INSTRUMENTS[part.instrument]
        role = part_role(part)
        part_roles[part.name] = role
        setting = ROLES[role] if options.role_balance else RoleSetting(
            role, gain=1.0, wet=1.0, timing_sd=0.006, pan_scale=1.0)
        performed = perform_part(score, part, role=role)
        override = _part_players_override(part)
        players = override if override is not None else _player_count(
            spec.players, options.players_scale)
        if options.players_scale <= 0:
            players = 1
        players_total += players
        profiles = _player_profiles(
            rng, players, options, setting.timing_sd * options.timing_scale)
        stem = np.zeros((count, 2)) if options.collect_stems else None

        # 管楽器はフレーズを通して描き、管の状態を持ち越す。
        # 和音は奏者を分けて担当し、奏者ごとに音の列を作る。
        if spec.core not in ("percussion", "guitar"):
            groups_tmp: dict[float, list[PerformedNote]] = {}
            for note in performed:
                groups_tmp.setdefault(round(note.start_seconds, 6),
                                      []).append(note)
            avg_group = (np.mean([len(g) for g in groups_tmp.values()])
                         if groups_tmp else 1.0)
            assigned_notes: dict[int, list[PerformedNote]] = {
                player: [] for player in range(players)}
            for group in groups_tmp.values():
                for note_index, note in enumerate(group):
                    assigned = [p for p in range(players)
                                if p % len(group) == note_index % len(group)]
                    if not assigned:
                        assigned = [note_index % players]
                    for player in assigned:
                        assigned_notes[player].append(note)
                        voices += 1
            section_timing = float(rng.normal(0, 0.0018)) if players > 1 else 0.0
            divisor = np.sqrt(max(1.0, players / max(avg_group, 1.0)))
            for player, player_notes in assigned_notes.items():
                if not player_notes:
                    continue
                profile = profiles[player]
                # 休みが長い所と、ミュートの切り替えでフレーズを分ける
                segments: list[list[PerformedNote]] = [[player_notes[0]]]
                for note in player_notes[1:]:
                    previous = segments[-1][-1]
                    gap = note.start_seconds - (
                        previous.start_seconds + previous.duration_seconds)
                    mute_change = bool(note.annotations.get("mute")) != bool(
                        previous.annotations.get("mute"))
                    if gap > 0.4 or gap < -0.01 or mute_change:
                        segments.append([note])
                    else:
                        segments[-1].append(note)
                pan = float(np.clip(
                    spec.pan * setting.pan_scale
                    + (player - (players - 1) / 2) * 0.05, -0.85, 0.85))
                for segment_notes in segments:
                    seed = int(rng.integers(1, 2 ** 31 - 1))
                    signal = render_performed_phrase(
                        spec, segment_notes, sample_rate, seed=seed,
                        detune_cents=profile.detune_cents,
                        vibrato_phase=profile.vibrato_phase,
                        gain_scale=profile.gain / divisor * setting.gain,
                        vibrato_rate_scale=profile.vibrato_rate_scale,
                        vibrato_depth_scale=profile.vibrato_depth_scale,
                        vibrato_onset=profile.vibrato_onset,
                        noise_scale=profile.noise_scale,
                        tone_scale=profile.tone_scale)
                    # 後ろの列ほど遠く、空気で高い音が少し落ちる
                    if spec.row:
                        cutoff = max(5200.0, 12500.0 - 1900.0 * spec.row)
                        signal = sosfilt(
                            butter(2, cutoff, btype="low", fs=sample_rate,
                                   output="sos"), signal)
                        signal = signal / (1.0 + 0.055 * spec.row)
                    timing = section_timing + (
                        profile.timing_seconds if players > 1 else 0.0)
                    place(signal,
                          segment_notes[0].start_seconds + timing
                          + spec.row * 0.0025 - spec.onset_seconds,
                          pan, (0.3 + 0.14 * spec.row) * setting.wet, stem)
            if stem is not None:
                stems[part.name] = stem
            continue

        # 和音（同じ開始時刻の複数音）は奏者を分けて担当する
        groups: dict[float, list[PerformedNote]] = {}
        for note in performed:
            groups.setdefault(round(note.start_seconds, 6), []).append(note)

        for group in groups.values():
            for note_index, note in enumerate(group):
                if spec.core in ("percussion", "guitar"):
                    assigned = [0]
                else:
                    assigned = [p for p in range(players)
                                if p % len(group) == note_index % len(group)]
                    if not assigned:
                        assigned = [note_index % players]
                for player in assigned:
                    voices += 1
                    profile = profiles[player]
                    # 音ごとの小さな揺らぎは、奏者の癖に足す形で入れる
                    timing = profile.timing_seconds + float(
                        rng.normal(0, setting.timing_sd * 0.35)) \
                        if players > 1 else 0.0
                    seed = int(rng.integers(1, 2 ** 31 - 1))
                    if spec.core == "percussion":
                        signal = _render_percussion_note(
                            spec, note, sample_rate, seed)
                        signal = signal * spec.gain * profile.gain \
                            * setting.gain
                    elif spec.core == "guitar":
                        signal = _render_guitar_note(
                            spec, note, sample_rate, seed)
                        signal = signal * spec.gain * profile.gain \
                            * setting.gain
                        if len(group) > 1 and not note.annotations.get(
                                "nostrum"):
                            # コード弾きのストローク: 弦ごとの時間差
                            order = (len(group) - 1 - note_index
                                     if note.annotations.get("upstroke")
                                     else note_index)
                            timing += order * 0.012
                    else:
                        signal = render_performed_note(
                            spec, note, sample_rate, seed=seed,
                            detune_cents=profile.detune_cents,
                            vibrato_phase=profile.vibrato_phase,
                            gain_scale=profile.gain
                            / np.sqrt(len(assigned)) * setting.gain,
                            vibrato_rate_scale=profile.vibrato_rate_scale,
                            vibrato_depth_scale=profile.vibrato_depth_scale,
                            vibrato_onset=profile.vibrato_onset,
                            noise_scale=profile.noise_scale)
                    pan = float(np.clip(
                        spec.pan * setting.pan_scale
                        + (player - (players - 1) / 2) * 0.05, -0.85, 0.85))
                    place(signal,
                          note.start_seconds + timing
                          + spec.row * 0.0025 - spec.onset_seconds,
                          pan, (0.3 + 0.14 * spec.row) * setting.wet, stem)
        if stem is not None:
            stems[part.name] = stem

    ir = _hall_ir(sample_rate, options.hall_decay_seconds, options.seed)
    wet = np.column_stack([
        fftconvolve(wet_send[:, 0], ir[:, 0])[:count],
        fftconvolve(wet_send[:, 1], ir[:, 1])[:count],
    ])
    dry_rms = float(np.sqrt(np.mean(dry ** 2))) + 1e-12
    wet_rms = float(np.sqrt(np.mean(wet ** 2))) + 1e-12
    reverb = wet * (options.hall_wet * dry_rms / wet_rms)
    mix = _bus_saturate(dry + reverb, options.bus_saturation)
    peak = float(np.max(np.abs(mix))) if mix.size else 0.0
    info = RenderInfo(
        duration_seconds=total_seconds,
        voices=voices,
        players_total=players_total,
        render_seconds=time.perf_counter() - started,
        peak_before_normalize=peak,
        dry_rms=dry_rms,
        reverb_ratio=float(np.sqrt(np.mean(reverb ** 2))) / dry_rms,
        part_roles=part_roles,
        stems=stems,
        warnings=warnings,
    )
    return mix, info


def _render_guitar_note(spec, note: PerformedNote, sample_rate: int,
                        seed: int) -> np.ndarray:
    """ギター1音。スタッカートはカッティングとして短く切る。"""
    velocity = float(np.clip(note.dynamic, 0.05, 1.0))
    if "accent" in note.articulations or "marcato" in note.articulations:
        velocity = min(1.0, velocity * 1.2)
    mute = bool(note.annotations.get("mute")) \
        or "staccato" in note.articulations
    palm_mute = bool(note.annotations.get("palm"))
    decay = 0.35 if mute else 2.6
    duration = max(note.duration_seconds, decay) if not mute \
        else max(note.duration_seconds, 0.3)
    excitation = "finger" if note.annotations.get("finger") else "pick"
    drive = note.annotations.get("drive")
    pickup = note.annotations.get("pickup", "bridge")
    return render_guitar(
        spec, note.midi, duration, velocity, sample_rate, seed=seed,
        mute=mute, palm_mute=palm_mute, excitation=excitation,
        pickup=pickup if isinstance(pickup, str) else "bridge",
        drive=float(drive) if isinstance(drive, (int, float)) else None)


def _render_percussion_note(spec, note: PerformedNote, sample_rate: int,
                            seed: int) -> np.ndarray:
    velocity = float(np.clip(note.dynamic, 0.05, 1.0))
    if "accent" in note.articulations or "marcato" in note.articulations:
        velocity = min(1.0, velocity * 1.25)
    kind = spec.perc_kind
    decay = {"cymbals": 3.4, "timpani": 2.6, "chimes": 3.2, "triangle": 2.6,
             "glockenspiel": 2.0, "vibraphone": 2.6, "ride": 1.8,
             "hi_hat": 0.35, "bass_drum": 1.4, "tambourine": 0.9}.get(kind, 0.9)
    open_value = note.annotations.get("open", 0.0)
    open_amount = float(open_value) if isinstance(open_value, (int, float)) \
        else 0.75
    if kind == "hi_hat" and open_amount > 0:
        decay = max(decay, 0.35 + 1.5 * open_amount)
    dampen = bool(note.annotations.get("choke")
                  or note.annotations.get("dampen")
                  or "staccato" in note.articulations
                  and kind in ("cymbals", "triangle", "vibraphone"))
    duration = max(note.duration_seconds, decay)
    if note.annotations.get("roll"):
        # ロールは楽器ごとに打つ速さが違い、左右の手で強さと時刻が
        # 少しずつ違う。強弱が上がるほど速く、強く打つ。
        rates = {"timpani": 11, "snare": 16, "bass_drum": 8,
                 "cymbals": 10, "triangle": 16, "tambourine": 14,
                 "marimba": 12, "vibraphone": 12, "xylophone": 13,
                 "glockenspiel": 13, "chimes": 9, "ride": 11,
                 "hi_hat": 14}
        rate = rates.get(kind, 12) * (0.82 + 0.35 * velocity)
        hits = max(2, int(note.duration_seconds * rate))
        total = int((note.duration_seconds + decay * 0.55) * sample_rate)
        signal = np.zeros(total)
        rng = np.random.default_rng(seed)
        for hit in range(hits):
            progress = hit / max(hits - 1, 1)
            hit_velocity = velocity * float(np.clip(
                rng.normal(0.92 if hit % 2 else 1.0, 0.07), 0.55, 1.15))
            # ロールの終わりは少し持ち上げて、余韻へ渡す
            hit_velocity *= 0.88 + 0.22 * progress
            one = render_percussion(
                spec, note.midi, decay, min(hit_velocity, 1.0),
                sample_rate, seed=seed + hit * 13,
                open_amount=open_amount, dampen=dampen,
                strike_position=0.26 if hit % 2 else 0.34)
            start = int((hit / rate + rng.normal(0, 0.0035)) * sample_rate)
            start = max(0, start)
            end = min(total, start + one.size)
            if end > start:
                signal[start:end] += one[:end - start] * 0.52
        return signal
    return render_percussion(spec, note.midi, duration, velocity,
                             sample_rate, seed=seed,
                             open_amount=open_amount, dampen=dampen)
