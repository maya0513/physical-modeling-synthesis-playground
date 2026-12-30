"""導波管の持続音: クラリネット、フルート、擦弦。

出典: Smith (1992) "Physical Modeling Using Digital Waveguides"、
McIntyre, Schumacher & Woodhouse (1983) の非線形励振の枠組み。
いずれも簡易版で、励振部の非線形関数とループ内低域通過フィルタで
自励振動を作る。実楽器の再現ではなく、励振パラメータを発音途中で
変えたときに音がどう応答するかを見るための実装。
"""

from __future__ import annotations

import numpy as np

from .audio import SAMPLE_RATE


def _fractional_read(history: np.ndarray, position: float) -> float:
    index = int(np.floor(position))
    frac = position - index
    if index < 0:
        return 0.0
    if index + 1 >= history.size:
        return float(history[index])
    return float(history[index] * (1.0 - frac) + history[index + 1] * frac)


def _envelope(count: int, duration: float, sample_rate: int,
              attack: float, release: float) -> np.ndarray:
    t = np.arange(count) / sample_rate
    return (np.minimum(1.0, t / attack)
            * np.minimum(1.0, np.maximum(0.0, (duration - t) / release)))


def _curve(values: float | np.ndarray | None, count: int,
           default: float) -> np.ndarray:
    """定数か、時間変化する配列かを、長さcountの配列にそろえる。"""
    if values is None:
        return np.full(count, default)
    array = np.asarray(values, dtype=np.float64)
    if array.ndim == 0:
        return np.full(count, float(array))
    if array.size != count:
        # 制御点列として線形補間する
        return np.interp(np.linspace(0.0, 1.0, count),
                         np.linspace(0.0, 1.0, array.size), array)
    return array


def clarinet(freq: float = 220.0, duration: float = 2.5,
             sample_rate: int = SAMPLE_RATE,
             breath_pressure: float | np.ndarray = 0.5,
             reed_stiffness: float = 1.0, seed: int = 1) -> np.ndarray:
    """閉管の導波管＋リード弁。奇数倍音が主になる。

    breath_pressure: 定数か制御点列。発音途中の息圧変化を試せる。
    reed_stiffness: 大きいほどリードが閉じやすく、発振しにくくなる。
    """
    count = int(duration * sample_rate)
    breath = _curve(breath_pressure, count, 0.5) * _envelope(
        count, duration, sample_rate, 0.08, 0.15)
    rng = np.random.default_rng(seed)
    noise = rng.standard_normal(count) * 0.01
    a = 0.35  # ループ内低域通過の係数
    delay = sample_rate / (2.0 * freq) - (1.0 - a) / a
    signal = np.zeros(count)
    lowpass = 0.0
    dc = 0.0
    for n in range(count):
        lowpass += a * (_fractional_read(signal, n - delay) - lowpass)
        dp = breath[n] + noise[n] - lowpass
        opening = np.clip(1.0 - reed_stiffness * dp, 0.0, 1.2)
        flow = opening * np.sign(dp) * np.sqrt(abs(dp) + 1e-9)
        dc += 0.001 * (flow - dc)
        signal[n] = -0.92 * lowpass + 0.3 * (flow - dc)
    return signal * 0.2


def flute(freq: float = 440.0, duration: float = 2.5,
          sample_rate: int = SAMPLE_RATE,
          breath_pressure: float | np.ndarray = 0.5,
          jet_delay_ratio: float = 0.8, seed: int = 1) -> np.ndarray:
    """開管の導波管＋ジェット駆動。jet_delay_ratioで発振モードが変わる。"""
    count = int(duration * sample_rate)
    breath = _curve(breath_pressure, count, 0.5) * _envelope(
        count, duration, sample_rate, 0.08, 0.15)
    rng = np.random.default_rng(seed)
    noise = rng.standard_normal(count) * 0.02
    a = 0.3
    delay = sample_rate / (2.0 * freq) - 0.25 * (1.0 - a) / a
    jet_delay = delay * jet_delay_ratio
    signal = np.zeros(count)
    lowpass = 0.0
    dc = 0.0
    for n in range(count):
        lowpass += a * (_fractional_read(signal, n - delay) - lowpass)
        x = breath[n] + noise[n] - 1.2 * _fractional_read(signal, n - jet_delay)
        jet = np.tanh(2.0 * x)
        dc += 0.001 * (jet - dc)
        signal[n] = -0.92 * lowpass + 0.4 * (jet - dc)
    return signal * 0.25


def bowed_string(freq: float = 220.0, duration: float = 2.5,
                 sample_rate: int = SAMPLE_RATE,
                 bow_velocity: float | np.ndarray = 0.5,
                 bow_force: float | np.ndarray = 1.0,
                 seed: int = 1) -> np.ndarray:
    """導波管弦＋弓の摩擦。スティック・スリップで自励振動する。

    bow_velocity / bow_force: 定数か制御点列。範囲を外れると
    発振しない、または高次モードに飛ぶことがある（それも観察対象）。
    """
    count = int(duration * sample_rate)
    velocity = _curve(bow_velocity, count, 0.5) * _envelope(
        count, duration, sample_rate, 0.1, 0.2)
    force = _curve(bow_force, count, 1.0)
    rng = np.random.default_rng(seed)
    noise = rng.standard_normal(count) * 0.005
    a = 0.25
    delay = sample_rate / freq - (1.0 - a) / a
    signal = np.zeros(count)
    # 弦に小さな初期変位を与えて、発振の立ち上がりを助ける
    seed_length = min(count, int(delay))
    signal[:seed_length] = 0.25 * np.sin(
        2.0 * np.pi * freq * np.arange(seed_length) / sample_rate)
    lowpass = 0.0
    dc = 0.0
    for n in range(seed_length, count):
        lowpass += a * (_fractional_read(signal, n - delay) - lowpass)
        dv = velocity[n] + noise[n] - 2.0 * lowpass
        # 摩擦係数: 相対速度が小さいところで大きく、滑ると下がる（Stribeck効果）
        mu = np.tanh(3.0 * dv) * np.exp(-2.5 * abs(dv)) + 0.25 * np.tanh(dv)
        dc += 0.001 * (mu - dc)
        signal[n] = 0.96 * lowpass + force[n] * 0.5 * (mu - dc)
    return signal
