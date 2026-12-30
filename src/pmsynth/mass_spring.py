"""質量・ばねネットワーク。

出典: Cadoz, Luciani & Florens (1993) CORDIS-ANIMA の質量・相互作用の考え方。
質点とばねと減衰を組み立て、ニュートンの運動方程式をそのまま積分する。
導波管やモーダル合成と違い、物体の形をネットワークの形として持つ。
"""

from __future__ import annotations

import numpy as np

from .audio import SAMPLE_RATE


def mass_spring_string(freq: float = 220.0, duration: float = 3.0,
                       sample_rate: int = SAMPLE_RATE, masses: int = 48,
                       t60: float = 3.0, strike_position: float = 0.28,
                       pickup_position: float = 0.62,
                       nonlinearity: float = 0.0,
                       mallet_hardness: float = 0.5,
                       internal_damping: float = 8.0) -> np.ndarray:
    """両端固定の1次元鎖を叩く。

    nonlinearity: ばねの硬化の強さ。大きいほど、強く叩いたときに
    音高が上ずって金属的になる。
    mallet_hardness: 0で柔らかい（狭い周波数帯だけ励振）、1で硬い。
    """
    count = int(duration * sample_rate)
    dt = 1.0 / sample_rate
    # 鎖の基本周波数 f1 = (1/pi)*sqrt(k/m)*sin(pi/(2(N+1))) から k/m を決める
    omega_factor = np.sin(np.pi / (2.0 * (masses + 1)))
    stiffness = (np.pi * freq / omega_factor) ** 2  # k/m
    # 安定条件: sqrt(k/m)*dt が1を超えないこと。超える場合はサブステップ。
    substeps = max(1, int(np.ceil(np.sqrt(stiffness) * dt / 0.7)))
    sub_dt = dt / substeps
    damping = np.log(1000.0) / t60  # 速度比例の減衰率

    position = np.zeros(masses)
    velocity = np.zeros(masses)
    strike_index = int(np.clip(strike_position, 0.02, 0.98) * (masses - 1))
    pickup_index = int(np.clip(pickup_position, 0.02, 0.98) * (masses - 1))
    # マレットの接触を、打撃点まわりの初期速度分布として近似する。
    # 硬いほど分布が狭く、高次モードまで励振される。
    width = 0.5 + (1.0 - mallet_hardness) * masses * 0.15
    indices = np.arange(masses)
    velocity += 20.0 * np.exp(-0.5 * ((indices - strike_index) / width) ** 2)

    signal = np.zeros(count)
    for n in range(count):
        for _ in range(substeps):
            stretch = np.empty(masses + 1)
            stretch[0] = position[0]
            stretch[1:-1] = position[1:] - position[:-1]
            stretch[-1] = -position[-1]
            # 非線形ばね: 伸び0.005を基準に硬化する。力 = k*(s + alpha*(s/0.005)^2*s)
            force = stiffness * (stretch + nonlinearity * (stretch / 0.005) ** 2 * stretch)
            # Kelvin-Voigt型の内部減衰: 伸び速度に比例する力。高次モードほど早く弱まる。
            stretch_rate = np.empty(masses + 1)
            stretch_rate[0] = velocity[0]
            stretch_rate[1:-1] = velocity[1:] - velocity[:-1]
            stretch_rate[-1] = -velocity[-1]
            force = force + internal_damping * stretch_rate
            acceleration = force[1:] - force[:-1] - damping * velocity
            velocity += acceleration * sub_dt
            position += velocity * sub_dt
        signal[n] = velocity[pickup_index] / 20.0
    return signal


def mass_spring_membrane(freq: float = 196.0, duration: float = 3.0,
                         sample_rate: int = SAMPLE_RATE, grid: int = 20,
                         t60: float = 2.5, strike: tuple[float, float] = (0.35, 0.4),
                         pickup: tuple[float, float] = (0.65, 0.6)) -> np.ndarray:
    """2次元格子の質量・ばね膜。周辺は固定。

    freq は基本モードの目安。格子が粗いため、モード比は円形膜の
    解析値とはずれる。そのずれ自体がこの方式の性質。
    """
    count = int(duration * sample_rate)
    dt = 1.0 / sample_rate
    # 正方形膜の基本周波数 f11 = (c/2)*sqrt(2)/L、離散化では
    # omega^2 = (k/m)*4*(sin^2(pi/(2(N+1))) + sin^2(pi/(2(N+1))))
    s = np.sin(np.pi / (2.0 * (grid + 1)))
    stiffness = (2.0 * np.pi * freq) ** 2 / (8.0 * s ** 2)
    substeps = max(1, int(np.ceil(2.0 * np.sqrt(stiffness) * dt / 0.7)))
    sub_dt = dt / substeps
    damping = np.log(1000.0) / t60

    position = np.zeros((grid, grid))
    velocity = np.zeros((grid, grid))
    si = int(np.clip(strike[0], 0.05, 0.95) * (grid - 1))
    sj = int(np.clip(strike[1], 0.05, 0.95) * (grid - 1))
    pi = int(np.clip(pickup[0], 0.05, 0.95) * (grid - 1))
    pj = int(np.clip(pickup[1], 0.05, 0.95) * (grid - 1))
    ii, jj = np.meshgrid(np.arange(grid), np.arange(grid), indexing="ij")
    width = max(1.5, grid * 0.16)
    velocity += np.exp(-0.5 * (((ii - si) / width) ** 2 + ((jj - sj) / width) ** 2))

    signal = np.zeros(count)
    for n in range(count):
        for _ in range(substeps):
            padded = np.pad(position, 1)
            laplacian = (padded[:-2, 1:-1] + padded[2:, 1:-1]
                         + padded[1:-1, :-2] + padded[1:-1, 2:]
                         - 4.0 * position)
            acceleration = stiffness * laplacian - damping * velocity
            velocity += acceleration * sub_dt
            position += velocity * sub_dt
        signal[n] = velocity[pi, pj]
    return signal
