"""物体が好んで震える成分（モード）の集まりを描く共通部品。

太鼓の皮、金属板、棒、弦は、どれも決まった高さの成分が
それぞれの速さで消えていく音として表せる。ここではその計算だけを持ち、
どの成分がどれだけ出るかは楽器ごとのファイルが決める。
"""

from __future__ import annotations

import numpy as np
from numba import njit


@njit(cache=True, fastmath=True)
def render_modes(count, freqs, amps, taus, phases, sample_rate):
    """減衰する正弦波の集まりを描く。各音は前の2サンプルから作る。"""
    signal = np.zeros(count)
    for mode in range(freqs.shape[0]):
        omega = 2.0 * np.pi * freqs[mode] / sample_rate
        radius = np.exp(-1.0 / (taus[mode] * sample_rate))
        coeff = 2.0 * radius * np.cos(omega)
        radius_sq = radius * radius
        amp = amps[mode]
        phase = phases[mode]
        prev2 = amp * np.cos(phase)
        if count > 0:
            signal[0] += prev2
        if count > 1:
            prev1 = amp * radius * np.cos(omega + phase)
            signal[1] += prev1
            for n in range(2, count):
                value = coeff * prev1 - radius_sq * prev2
                signal[n] += value
                prev2 = prev1
                prev1 = value
    return signal
