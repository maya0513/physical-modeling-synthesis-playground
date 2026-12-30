"""Karplus-Strong撥弦と、その拡張。

出典: Karplus & Strong (1983), Jaffe & Smith (1983)。
遅延線を1周期分まわし、ループ内の低域通過フィルタで高域から先に
エネルギーを失わせる。分数遅延は線形補間で読み、フィルタの位相遅れ分を
遅延長から差し引いて調律する。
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


def karplus_strong(freq: float = 220.0, duration: float = 3.0,
                   sample_rate: int = SAMPLE_RATE, t60: float = 3.0,
                   brightness: float = 0.5, pick_position: float = 0.2,
                   excitation: str = "triangle", seed: int = 1) -> np.ndarray:
    """撥弦を描画する。

    brightness: 0で暗く、1で明るい。ループ内1次低域通過の係数に写す。
    pick_position: 弦長に対する撥弦位置。0.5では偶数倍音が消える。
    t60: 基本音が-60dB落ちるまでの秒数の目安。
    excitation: "triangle"（初期変位が三角形）か "noise"（ノイズバースト）。
    """
    if not 0.0 < pick_position < 1.0:
        raise ValueError("pick_position must be in (0, 1)")
    count = int(duration * sample_rate)
    # 明るさ -> 1次低域通過の係数 a。a=1でフィルタなし（最も明るい）。
    a = 0.08 + 0.84 * float(np.clip(brightness, 0.0, 1.0)) ** 2
    # 1次低域通過の低周波での位相遅れはおよそ (1-a)/a サンプル。
    phase_delay = (1.0 - a) / a
    period = sample_rate / freq
    delay = max(2.0, period - phase_delay)
    # 1周期ごとの利得。t60秒で-60dBになるよう決める。
    gain = 10.0 ** (-3.0 / (freq * t60))

    rng = np.random.default_rng(seed)
    signal = np.zeros(count)
    first = min(count, int(np.ceil(period)))
    phase = np.arange(first) / period
    if excitation == "triangle":
        # 撥弦位置で頂点になる三角形。倍音の大きさは sin(k*pi*beta)/k^2 に比例する。
        signal[:first] = np.where(
            phase < pick_position,
            phase / pick_position,
            (1.0 - phase) / (1.0 - pick_position),
        ) - 0.5
    elif excitation == "noise":
        noise = rng.standard_normal(first)
        # 撥弦位置のコムフィルタ: betaの位置で節になる倍音を消す。
        shift = int(round(pick_position * period))
        combed = noise.copy()
        if 0 < shift < first:
            combed[shift:] -= noise[:-shift]
        signal[:first] = combed
    else:
        raise ValueError(f"unknown excitation: {excitation}")

    lowpass_state = 0.0
    for n in range(first, count):
        delayed = _fractional_read(signal, n - delay)
        lowpass_state += a * (delayed - lowpass_state)
        signal[n] = gain * lowpass_state
    return signal
