"""打楽器の物理モデル。

打楽器の音は、叩かれた物体が好んで震える成分の集まりと、
部品同士がぶつかる短い音でできている。楽器ごとに次を分けて作る。

- 皮・棒・筒・金属板の震え（成分の高さ、大きさ、消える速さ）
- マレットやスティックが触れている時間。長く触れるほど音は丸く、
  強く叩くほど接触が短くなって高い成分が出る。
- スネアの響き線、タンバリンの鈴のような、小さな衝突の粒
- シンバルの、強く叩いたときに少し遅れて高い音が開く感じ
- 手やペダルで止める奏法

出典:
- Fletcher & Rossing (1998) "The Physics of Musical Instruments"
- Rossing (1982) "The Physics of Kettledrums"（ティンパニの成分の並び）
- Rossing et al. (1992) "Acoustics of Snare Drums"（響き線）
- Cook (1997) "Physically Informed Sonic Modeling (PhISM):
  Synthesis of Percussive Sounds"
- Ducceschi & Touzé (2015) "Modal Approach for Nonlinear Vibrations
  of Damped Impacted Plates"（シンバルの開き）
- Adrien (1991) "The Missing Link: Modal Synthesis"

成分の比は文献の傾向、大きさと消える速さは自前で決めた近似で、
特定の実機の実測ではない。
"""

from __future__ import annotations

import numpy as np
from scipy.signal import butter, sosfilt

from .audio import SAMPLE_RATE, midi_to_freq
from .modes import render_modes


def _contact_gain(freqs: np.ndarray, contact_seconds: float) -> np.ndarray:
    """マレットが触れている時間が長いほど、高い成分が出ない。"""
    return 1.0 / (1.0 + (freqs * contact_seconds / 0.7) ** 2)


def _table_modes(base_freq: float, ratios, amps, t60s, velocity: float,
                 contact_seconds: float, rng: np.random.Generator,
                 split_cents: float = 0.0, strike_position: float = 0.3):
    """成分の表から、描画用の高さ・大きさ・消える速さ・位相を作る。"""
    ratios = np.array(ratios, dtype=np.float64)
    freqs = base_freq * ratios
    amps = np.array(amps, dtype=np.float64)
    # 叩く場所で節になる成分は出にくい（近似）
    shape = 0.35 + 0.65 * np.abs(
        np.sin(np.pi * np.arange(1, ratios.size + 1) * strike_position))
    amps = amps * shape * _contact_gain(freqs, contact_seconds)
    taus = np.array(t60s, dtype=np.float64) / 6.91
    phases = rng.uniform(0.0, 2.0 * np.pi, size=ratios.size)
    if split_cents > 0:
        # 近い高さの成分が2つあると、音量がゆっくり波打つ
        freqs = np.concatenate([freqs * 2 ** (-split_cents / 2400.0),
                                freqs * 2 ** (split_cents / 2400.0)])
        amps = np.concatenate([amps * 0.62, amps * 0.48])
        taus = np.concatenate([taus, taus * 0.82])
        phases = np.concatenate([phases, phases + 0.7])
    return freqs, amps, taus, phases


def _band_noise(count: int, sample_rate: int, seed: int, low: float,
                high: float, decay: float, attack: float = 0.001,
                tail_decay: float | None = None,
                tail_level: float = 0.25) -> np.ndarray:
    """帯域を絞った雑音。速く消える部分と、遅く残る尾を持つ。"""
    rng = np.random.default_rng(seed)
    noise = rng.standard_normal(count)
    high = min(high, sample_rate * 0.46)
    if low <= 20:
        sos = butter(2, high, btype="low", fs=sample_rate, output="sos")
    elif high >= sample_rate * 0.45:
        sos = butter(2, low, btype="high", fs=sample_rate, output="sos")
    else:
        sos = butter(2, [low, high], btype="band", fs=sample_rate,
                     output="sos")
    filtered = sosfilt(sos, noise)
    # 帯域で音量が変わらないよう、最初の部分でそろえる
    head = filtered[:min(count, int(0.05 * sample_rate))]
    scale = np.sqrt(np.mean(head ** 2)) + 1e-9
    filtered = filtered / scale * 0.32
    t = np.arange(count) / sample_rate
    envelope = np.exp(-t / max(decay, 1e-4))
    if tail_decay is not None:
        envelope = envelope + tail_level * np.exp(-t / tail_decay)
    envelope *= 1.0 - np.exp(-t / max(attack, 1e-4))
    return filtered * envelope


def _grains(count: int, sample_rate: int, seed: int, rate_start: float,
            rate_end: float, duration: float, low: float, high: float,
            level: float) -> np.ndarray:
    """小さな衝突の粒。響き線や鈴が跳ねてぶつかる音。"""
    rng = np.random.default_rng(seed)
    signal = np.zeros(count)
    # 粒の間隔はだんだん広がる
    times = []
    t = 0.0
    while t < duration:
        rate = rate_start + (rate_end - rate_start) * (t / max(duration, 1e-6))
        t += rng.exponential(1.0 / max(rate, 1.0))
        if t < duration:
            times.append(t)
    burst_len = int(0.006 * sample_rate)
    for hit in times:
        start = int(hit * sample_rate)
        if start >= count:
            break
        end = min(count, start + burst_len)
        length = end - start
        noise = rng.standard_normal(length)
        sos = butter(2, [low, min(high, sample_rate * 0.46)], btype="band",
                     fs=sample_rate, output="sos")
        burst = sosfilt(sos, noise)
        envelope = np.exp(-np.arange(length) / (0.0016 * sample_rate))
        fade = np.exp(-hit / max(duration * 0.7, 1e-6))
        signal[start:end] += burst * envelope * level * fade
    return signal


def _cymbal_modes(count: int, sample_rate: int, seed: int, velocity: float,
                  mode_count: int, low: float, high: float,
                  t60: float, opening: float) -> np.ndarray:
    """シンバルの密集した成分。強く叩くと高い成分が遅れて開く。"""
    rng = np.random.default_rng(seed)
    # 高い方ほど成分が密集する
    u = rng.random(mode_count)
    freqs = low * (high / low) ** (u ** 0.72)
    order = np.argsort(freqs)
    freqs = freqs[order]
    # 成分ごとの大きさはばらつき、高い方ほど小さい
    amps = rng.uniform(0.35, 1.0, mode_count) \
        / (1.0 + (freqs / 2600.0) ** 0.85)
    amps *= 0.16 / np.sqrt(mode_count / 100.0)
    taus = (t60 / 6.91) / (1.0 + (freqs / 5200.0) ** 1.1)
    phases = rng.uniform(0.0, 2.0 * np.pi, mode_count)
    # 開き: 高い成分ほど、速く消える分を引いて遅れて鳴り出す形にする
    build = opening * np.clip((freqs - 1200.0) / 6000.0, 0.0, 1.0) \
        * (0.35 + 0.65 * velocity)
    all_freqs = np.concatenate([freqs, freqs])
    all_amps = np.concatenate([amps, -amps * build])
    all_taus = np.concatenate([taus, np.full(mode_count, 0.045)])
    all_phases = np.concatenate([phases, phases])
    return render_modes(count, all_freqs, all_amps, all_taus, all_phases,
                        sample_rate)


def _pitch_fall(signal: np.ndarray, amount_cents: float, sample_rate: int,
                tau: float = 0.12) -> np.ndarray:
    """強く叩いた膜の音程が、少し高く始まって下がる分。"""
    if amount_cents <= 0:
        return signal
    count = signal.size
    t = np.arange(count) / sample_rate
    advance = (amount_cents / 1200.0) * np.log(2.0) * tau \
        * (1.0 - np.exp(-t / tau))
    positions = np.arange(count) + advance * sample_rate
    return np.interp(positions, np.arange(count), signal,
                     left=signal[0], right=0.0)


def render_percussion(spec, midi: int, duration: float,
                      velocity: float, sample_rate: int = SAMPLE_RATE,
                      seed: int = 1, open_amount: float = 0.0,
                      dampen: bool = False,
                      strike_position: float = 0.3) -> np.ndarray:
    """打楽器1打。velocityは0..1で、音量だけでなく明るさも変える。

    open_amountはハイハットの開き具合（0で閉じ、1で開く）。
    dampenは手やペダルで止める奏法。
    """
    kind = spec.perc_kind
    freq = midi_to_freq(midi)
    velocity = float(np.clip(velocity, 0.03, 1.0))
    count = int(duration * sample_rate)
    rng = np.random.default_rng(seed)
    signal = np.zeros(count)

    def contact(base: float, exponent: float = 0.35) -> float:
        # 強く叩くほど接触は短くなり、高い成分が出る
        return base * (0.45 / max(velocity, 0.05)) ** exponent

    if kind == "timpani":
        # 釜の中の空気で成分の並びが整い、音程がはっきりする
        t60 = np.clip(4.8 * (82.0 / freq) ** 0.35, 2.2, 5.2)
        modes = _table_modes(
            freq,
            [0.82, 1.0, 1.50, 1.97, 2.44, 2.90, 3.36, 3.90],
            [0.28, 1.0, 0.78, 0.56, 0.36, 0.26, 0.16, 0.10],
            t60 * np.array([0.16, 1.0, 0.82, 0.66, 0.52, 0.42, 0.32, 0.24]),
            velocity, contact(0.0026, 0.45), rng,
            strike_position=strike_position)
        signal += render_modes(count, *modes, sample_rate)
        signal = _pitch_fall(signal, 14.0 * velocity ** 2, sample_rate)
        signal += 0.30 * _band_noise(count, sample_rate, seed + 1, 60, 900,
                                     0.018, attack=0.003)
    elif kind == "snare":
        modes = _table_modes(
            1.0,
            [185, 290, 395, 520, 760, 1050],
            [1.0, 0.55, 0.42, 0.26, 0.16, 0.10],
            [0.28, 0.20, 0.14, 0.09, 0.06, 0.04],
            velocity, contact(0.0006, 0.2), rng,
            strike_position=strike_position)
        signal += 0.72 * render_modes(count, *modes, sample_rate)
        # スティックの先の鋭い当たり
        signal += 0.55 * _band_noise(count, sample_rate, seed + 1, 1800,
                                     9500, 0.006, attack=0.0004)
        # 響き線: 帯域ごとの雑音と、小さな衝突の粒
        wire_level = 0.35 + 0.85 * velocity
        for index, (low, high, decay) in enumerate((
                (1500, 3400, 0.055), (2800, 5600, 0.075),
                (4500, 8500, 0.09), (6800, 12500, 0.07))):
            signal += wire_level * 0.30 * _band_noise(
                count, sample_rate, seed + 10 + index, low, high, decay,
                attack=0.002 + 0.002 * index, tail_decay=0.30,
                tail_level=0.16 + 0.22 * velocity)
        signal += _grains(count, sample_rate, seed + 30,
                          260.0 * velocity + 40.0, 35.0,
                          0.28 + 0.25 * velocity, 2600, 10500,
                          0.16 * wire_level)
    elif kind == "bass_drum":
        modes = _table_modes(
            52.0,
            [0.92, 1.0, 1.59, 2.30, 3.60, 4.80],
            [0.72, 1.0, 0.26, 0.34, 0.16, 0.08],
            [1.9, 1.6, 0.55, 0.34, 0.17, 0.09],
            velocity, contact(0.0042, 0.45), rng,
            strike_position=0.5)
        signal += render_modes(count, *modes, sample_rate)
        signal = _pitch_fall(signal, 22.0 * velocity ** 2, sample_rate,
                             tau=0.09)
        signal += 0.42 * _band_noise(count, sample_rate, seed + 1, 40, 650,
                                     0.022, attack=0.004)
    elif kind == "cymbals":
        signal += _cymbal_modes(count, sample_rate, seed, velocity,
                                mode_count=190, low=380, high=14500,
                                t60=3.4 + 2.2 * velocity, opening=0.92)
        signal += 0.34 * _band_noise(count, sample_rate, seed + 1, 2400,
                                     13500, 0.85, attack=0.035,
                                     tail_decay=2.6, tail_level=0.35)
        signal += 0.22 * _band_noise(count, sample_rate, seed + 2, 700,
                                     4200, 0.16, attack=0.002)
    elif kind == "hi_hat":
        openness = float(np.clip(open_amount, 0.0, 1.0))
        t60 = 0.07 + 1.7 * openness ** 1.6
        signal += _cymbal_modes(count, sample_rate, seed, velocity,
                                mode_count=110, low=5200, high=15500,
                                t60=t60, opening=0.25 + 0.55 * openness)
        signal += (0.34 + 0.3 * openness) * _band_noise(
            count, sample_rate, seed + 1, 6800, 15000,
            0.035 + 0.75 * openness, attack=0.0012,
            tail_decay=0.9, tail_level=0.30 * openness)
        if 0.15 < openness < 0.85:
            # 半開きでは2枚がこすれて、細かくぶつかる
            signal += _grains(count, sample_rate, seed + 30, 320, 90,
                              0.35, 6200, 14000, 0.10)
    elif kind == "ride":
        signal += _cymbal_modes(count, sample_rate, seed, velocity,
                                mode_count=150, low=650, high=14000,
                                t60=2.8, opening=0.45)
        # スティックの先の「ちん」という芯
        modes = _table_modes(
            1.0, [1180, 1740, 2630, 3890, 5420],
            [0.30, 0.42, 0.50, 0.38, 0.22],
            [0.55, 0.48, 0.42, 0.34, 0.24],
            velocity, contact(0.0005, 0.2), rng)
        signal += 0.55 * render_modes(count, *modes, sample_rate)
        signal += 0.30 * _band_noise(count, sample_rate, seed + 1, 3200,
                                     13000, 0.55, attack=0.018,
                                     tail_decay=1.8, tail_level=0.3)
    elif kind in ("glockenspiel", "xylophone", "marimba", "vibraphone"):
        tables = {
            # 棒の裏を削って成分の位置を整えた楽器と、削らない棒
            "marimba": ([1, 4.0, 10.0, 17.5], [1.0, 0.26, 0.09, 0.03],
                        0.0018, 0.45),
            "vibraphone": ([1, 4.0, 10.0, 17.5], [1.0, 0.30, 0.12, 0.04],
                           0.0015, 0.4),
            "xylophone": ([1, 3.0, 6.2, 11.0], [1.0, 0.42, 0.16, 0.05],
                          0.0007, 0.25),
            "glockenspiel": ([1, 2.756, 5.404, 8.933, 13.345],
                             [1.0, 0.52, 0.32, 0.17, 0.08], 0.0003, 0.2),
        }
        ratios, amps, contact_base, exponent = tables[kind]
        base_t60 = {
            "marimba": np.clip(2.6 * (196.0 / freq) ** 0.55, 0.45, 3.0),
            "vibraphone": np.clip(6.0 * (262.0 / freq) ** 0.4, 1.8, 7.0),
            "xylophone": np.clip(1.05 * (523.0 / freq) ** 0.5, 0.35, 1.3),
            "glockenspiel": np.clip(3.4 * (1046.0 / freq) ** 0.45, 1.2, 4.2),
        }[kind]
        t60s = base_t60 / np.array(ratios, dtype=np.float64) ** 0.72
        modes = _table_modes(freq, ratios, amps, t60s, velocity,
                             contact(contact_base, exponent), rng,
                             strike_position=0.5)
        tone = render_modes(count, *modes, sample_rate)
        if kind == "vibraphone":
            # 共鳴管の蓋が回って開閉し、音量がゆっくり波打つ
            t = np.arange(count) / sample_rate
            tone = tone * (0.72 + 0.28 * np.sin(2 * np.pi * 4.2 * t - 1.2))
        signal += tone
        # マレットの当たり。柔らかいほど低く短い
        noise_high = {"marimba": 2400, "vibraphone": 3200,
                      "xylophone": 6500, "glockenspiel": 9800}[kind]
        signal += 0.20 * _band_noise(count, sample_rate, seed + 1, 300,
                                     noise_high, 0.008, attack=0.001)
    elif kind == "chimes":
        # 金属の筒。聞こえる音程の場所には強い成分がなく、
        # 上の成分の並びから耳が音程を補う。
        modes = _table_modes(
            freq,
            [0.224, 0.617, 1.21, 2.00, 2.99, 4.17, 5.43],
            [0.05, 0.08, 0.16, 1.0, 0.72, 0.46, 0.24],
            [1.0, 1.5, 2.0, 5.2, 4.2, 2.6, 1.5],
            velocity, contact(0.0009, 0.3), rng, split_cents=5.0)
        signal += render_modes(count, *modes, sample_rate)
        signal += 0.24 * _band_noise(count, sample_rate, seed + 1, 900,
                                     7200, 0.012, attack=0.001)
    elif kind == "triangle":
        # 3本の辺がつながり、近い高さの成分が組になって波打つ
        centers = np.array([5450, 6920, 8460, 10480, 12900], dtype=float)
        centers *= float(rng.uniform(0.92, 1.08))
        freqs, amps, taus, phases = [], [], [], []
        for center in centers:
            for offset in (-0.006, 0.0, 0.007):
                freqs.append(center * (1.0 + offset))
                amps.append(0.20 * (5450.0 / center) ** 0.7)
                taus.append((3.6 * (5450.0 / center) ** 0.5) / 6.91)
                phases.append(rng.uniform(0, 2 * np.pi))
        signal += render_modes(count, np.array(freqs), np.array(amps),
                               np.array(taus), np.array(phases), sample_rate)
        signal += 0.30 * _band_noise(count, sample_rate, seed + 1, 5200,
                                     14500, 0.004, attack=0.0004)
    elif kind == "tambourine":
        # 皮の音と、枠の鈴が互いにぶつかる粒
        modes = _table_modes(
            1.0, [215, 342, 518], [0.55, 0.32, 0.18],
            [0.32, 0.20, 0.11], velocity, contact(0.0015, 0.35), rng)
        signal += 0.65 * render_modes(count, *modes, sample_rate)
        for index, (low, high) in enumerate(((2100, 4200), (4800, 7600),
                                             (7400, 11800))):
            signal += 0.22 * _band_noise(
                count, sample_rate, seed + 10 + index, low, high, 0.16,
                attack=0.004, tail_decay=0.55, tail_level=0.3)
        signal += _grains(count, sample_rate, seed + 30,
                          150.0 + 260.0 * velocity, 45.0,
                          0.30 + 0.22 * velocity, 3800, 12500, 0.20)
    else:
        raise ValueError(f"unknown percussion kind: {kind}")

    if dampen:
        # 手やペダルで止める。高い成分から先に消える近似として、
        # 全体を速く落としつつ高域も絞る。
        t = np.arange(count) / sample_rate
        signal = signal * np.exp(-t / 0.055)
        signal = sosfilt(butter(2, 2600, btype="low", fs=sample_rate,
                                output="sos"), signal)
    # 楽器ごとの音量のそろえと、強打ほど音量の差が開く形
    level = {"timpani": 1.35, "marimba": 1.4, "vibraphone": 0.88,
             "hi_hat": 3.1, "tambourine": 1.55, "glockenspiel": 0.70,
             "snare": 0.85, "bass_drum": 0.85, "triangle": 0.82}.get(kind, 1.0)
    return signal * level * (0.10 + 0.90 * velocity ** 1.25)
