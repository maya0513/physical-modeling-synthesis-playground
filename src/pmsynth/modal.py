"""モーダル合成。物体の固有振動モードを減衰共振器の集まりとして表す。

出典: Adrien (1991) "The Missing Link: Modal Synthesis"。
モード比の表は、弦・棒・円形膜・管については解析式から知られている値、
板と鐘については代表的な近似値を使う（実測値ではない）。
"""

from __future__ import annotations

import numpy as np
from scipy.signal import lfilter

from .audio import SAMPLE_RATE

# モード周波数比。先頭が基準（弦・棒・膜・管は基本音、鐘はプライム）。
MODE_RATIOS: dict[str, list[float]] = {
    # 弦は非調和性で後からずらす。ここでは整数倍。
    "string": [float(k) for k in range(1, 25)],
    # 自由-自由棒（マリンバのバー等）
    "bar": [1.0, 2.756, 5.404, 8.933, 13.345, 18.637],
    # 円形膜（ベッセル関数の零点の比）
    "membrane": [1.0, 1.594, 2.136, 2.295, 2.653, 2.918, 3.156, 3.501, 3.600, 3.982],
    # 自由円形板の近似
    "plate": [1.0, 2.08, 3.41, 4.25, 5.43, 6.79, 8.21, 9.79],
    # 開管
    "tube_open": [float(k) for k in range(1, 13)],
    # 閉管（奇数倍音のみ）
    "tube_closed": [float(k) for k in range(1, 24, 2)],
    # 鐘（ハム0.5、プライム1、ティアス1.19、クイント1.5、ノミナル2、近似）
    "bell": [0.5, 1.0, 1.19, 1.5, 2.0, 2.74, 3.36, 4.07, 5.43],
}

BELL_GAINS = [0.6, 1.0, 0.5, 0.35, 0.8, 0.4, 0.25, 0.15, 0.08]


def mode_table(model: str, freq: float, inharmonicity: float = 0.0,
               strike_position: float = 0.3) -> tuple[np.ndarray, np.ndarray]:
    """モード周波数と初期振幅を返す。

    inharmonicity: 弦の剛性係数B。f_k = k*f1*sqrt(1+B*k^2)。
    strike_position: 打撃・撥弦位置。弦と棒では節に当たるモードが消える。
    """
    if model not in MODE_RATIOS:
        raise ValueError(f"unknown model: {model}")
    ratios = np.array(MODE_RATIOS[model], dtype=np.float64)
    if model == "string" and inharmonicity > 0.0:
        k = ratios
        ratios = k * np.sqrt(1.0 + inharmonicity * k ** 2) / np.sqrt(1.0 + inharmonicity)
    freqs = freq * ratios

    if model == "bell":
        gains = np.array(BELL_GAINS, dtype=np.float64)
    elif model in ("string", "bar"):
        # 位置betaを叩くと、モード形 sin(k*pi*beta) に比例して励振される。
        k = np.arange(1, ratios.size + 1, dtype=np.float64)
        shape = np.abs(np.sin(k * np.pi * strike_position))
        gains = shape / k ** 1.5
    elif model == "membrane":
        gains = 1.0 / ratios ** 1.2
    else:
        gains = 1.0 / ratios
    return freqs, gains


def modal_synthesis(freq: float = 220.0, duration: float = 3.0,
                    sample_rate: int = SAMPLE_RATE, model: str = "bar",
                    t60: float = 3.0, damping_exponent: float = 0.7,
                    inharmonicity: float = 0.0,
                    strike_position: float = 0.3) -> np.ndarray:
    """減衰正弦波の和としてモーダル合成を描画する。

    damping_exponent: 高いモードほど早く減衰する度合い。
    モードkのT60は t60 * (f1/fk)^damping_exponent。
    """
    freqs, gains = mode_table(model, freq, inharmonicity, strike_position)
    keep = freqs < sample_rate * 0.45
    freqs, gains = freqs[keep], gains[keep]
    count = int(duration * sample_rate)
    t = np.arange(count) / sample_rate
    mode_t60 = t60 * (freq / freqs) ** damping_exponent
    alpha = np.log(1000.0) / mode_t60  # -60dBまでの減衰率
    signal = np.sum(
        gains[:, None] * np.exp(-alpha[:, None] * t[None, :])
        * np.sin(2.0 * np.pi * freqs[:, None] * t[None, :]),
        axis=0,
    )
    return signal


def modal_resonator_bank(excitation: np.ndarray, freq: float = 220.0,
                         sample_rate: int = SAMPLE_RATE, model: str = "plate",
                         t60: float = 3.0, damping_exponent: float = 0.7,
                         inharmonicity: float = 0.0,
                         strike_position: float = 0.3) -> np.ndarray:
    """励振信号を2次共振器バンクに通す形。外部信号で物体を叩ける。

    各モードは極半径 r = exp(-alpha/sr) の共振器で、インパルス応答は
    modal_synthesis の減衰正弦波と一致する。
    """
    freqs, gains = mode_table(model, freq, inharmonicity, strike_position)
    keep = freqs < sample_rate * 0.45
    freqs, gains = freqs[keep], gains[keep]
    mode_t60 = t60 * (freq / freqs) ** damping_exponent
    alpha = np.log(1000.0) / mode_t60
    out = np.zeros_like(np.asarray(excitation, dtype=np.float64))
    for f, gain, a in zip(freqs, gains, alpha):
        r = np.exp(-a / sample_rate)
        theta = 2.0 * np.pi * f / sample_rate
        # インパルス応答が gain * exp(-a t) * sin(2*pi*f*t) になる係数
        b = [0.0, gain * np.sin(theta)]
        denom = [1.0, -2.0 * r * np.cos(theta), r * r]
        out += lfilter(b, denom, excitation)
    return out
