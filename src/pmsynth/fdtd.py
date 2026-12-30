"""有限差分（FDTD）による膜と板。

出典: Bilbao (2005) "Sound Synthesis for Nonlinear Plates"、
Bilbao『Numerical Sound Synthesis』(2009) の有限差分の考え方。
偏微分方程式を格子上で直接解く。質量・ばね格子と数学的には近いが、
こちらは連続体の式と境界条件、安定条件（クーラン条件）から出発する。
"""

from __future__ import annotations

import numpy as np

from .audio import SAMPLE_RATE


class _Grid:
    """周辺固定の格子と、作業用バッファを使い回すラプラシアン。"""

    def __init__(self, grid: int):
        self.current = np.zeros((grid, grid))
        self.previous = np.zeros((grid, grid))
        self._padded = np.zeros((grid + 2, grid + 2))
        self._lap = np.zeros((grid, grid))
        self._lap2 = np.zeros((grid, grid))

    def laplacian(self, field: np.ndarray, out: np.ndarray) -> np.ndarray:
        padded = self._padded
        padded[1:-1, 1:-1] = field
        np.add(padded[:-2, 1:-1], padded[2:, 1:-1], out=out)
        out += padded[1:-1, :-2]
        out += padded[1:-1, 2:]
        out -= 4.0 * field
        return out

    def biharmonic(self, field: np.ndarray) -> np.ndarray:
        return self.laplacian(self.laplacian(field, self._lap), self._lap2)


def _bump(grid: int, strike: tuple[float, float], width_ratio: float) -> np.ndarray:
    si = int(np.clip(strike[0], 0.05, 0.95) * (grid - 1))
    sj = int(np.clip(strike[1], 0.05, 0.95) * (grid - 1))
    ii, jj = np.meshgrid(np.arange(grid), np.arange(grid), indexing="ij")
    width = max(2.0, grid * width_ratio)
    return np.exp(-0.5 * (((ii - si) / width) ** 2 + ((jj - sj) / width) ** 2))


def _pickup_index(grid: int, pickup: tuple[float, float]) -> tuple[int, int]:
    return (int(np.clip(pickup[0], 0.05, 0.95) * (grid - 1)),
            int(np.clip(pickup[1], 0.05, 0.95) * (grid - 1)))


def fdtd_membrane(freq: float = 196.0, duration: float = 3.0,
                  sample_rate: int = SAMPLE_RATE, grid: int = 36,
                  size: float = 0.3, t60: float = 2.5,
                  strike: tuple[float, float] = (0.35, 0.4),
                  pickup: tuple[float, float] = (0.65, 0.6)) -> np.ndarray:
    """正方形膜の波動方程式 u_tt = c^2 * laplacian(u) - 2*sigma*u_t。

    freq から波速cを決める: f11 = (c/2)*sqrt(2)/size。
    クーラン条件 c*dt/dx <= 1/sqrt(2) を満たすようサブステップする。
    """
    count = int(duration * sample_rate)
    dx = size / (grid + 1)
    wave_speed = 2.0 * freq * size / np.sqrt(2.0)
    courant = wave_speed / (sample_rate * dx)
    substeps = max(1, int(np.ceil(courant / 0.65)))
    lam2 = (courant / substeps) ** 2
    sigma = np.log(1000.0) / t60
    sub_dt = 1.0 / (sample_rate * substeps)

    state = _Grid(grid)
    state.current[:] = _bump(grid, strike, 0.16)
    state.previous[:] = state.current
    pi, pj = _pickup_index(grid, pickup)

    signal = np.zeros(count)
    damp_factor = 1.0 / (1.0 + sigma * sub_dt)
    velocity = np.zeros((grid, grid))
    for n in range(count):
        for _ in range(substeps):
            # ラプラシアン比例の減衰で、高次モードほど早く弱める
            np.subtract(state.current, state.previous, out=velocity)
            nxt = (2.0 * state.current
                   - state.previous * (1.0 - sigma * sub_dt)
                   + lam2 * state.laplacian(state.current, state._lap)
                   + 2.0 * sub_dt * state.laplacian(velocity, state._lap2)) * damp_factor
            state.previous, state.current = state.current, nxt
        signal[n] = state.current[pi, pj]
    return signal


def fdtd_plate(freq: float = 220.0, duration: float = 3.0,
               sample_rate: int = SAMPLE_RATE, grid: int = 16,
               size: float = 0.3, t60: float = 3.0,
               strike: tuple[float, float] = (0.35, 0.4),
               pickup: tuple[float, float] = (0.65, 0.6),
               nonlinear: float = 0.0) -> np.ndarray:
    """薄板の方程式 u_tt = -kappa^2 * biharmonic(u) - 2*sigma*u_t。

    単純支持（周辺で変位0）。freq は基本モードの目安で、
    omega11 = kappa * 2*(pi/size)^2 から kappa を決める。
    nonlinear はフォン・カルマン型の硬化を粗く入れる係数で、
    大きいほど強打時に音高が上ずる。
    """
    count = int(duration * sample_rate)
    dx = size / (grid + 1)
    kappa = 2.0 * np.pi * freq / (2.0 * (np.pi / size) ** 2)
    sigma = np.log(1000.0) / t60

    state = _Grid(grid)
    state.current[:] = _bump(grid, strike, 0.18)
    state.previous[:] = state.current
    pi, pj = _pickup_index(grid, pickup)

    # 安定条件の目安: sub_dt <= dx^2 / (4*kappa)。非線形硬化で実効的な
    # 剛性が上がる分も、初期変位から見積もってサブステップを増やす。
    initial_scale = 1.0 + nonlinear * float(np.mean(state.current ** 2))
    max_dt = dx ** 2 / (4.0 * kappa * np.sqrt(max(initial_scale, 1.0)))
    substeps = max(1, int(np.ceil(1.0 / (sample_rate * max_dt))))
    sub_dt = 1.0 / (sample_rate * substeps)
    coef = (kappa * sub_dt / dx ** 2) ** 2

    signal = np.zeros(count)
    damp_factor = 1.0 / (1.0 + sigma * sub_dt)
    velocity = np.zeros((grid, grid))
    for n in range(count):
        for _ in range(substeps):
            np.subtract(state.current, state.previous, out=velocity)
            stiffness_scale = min(
                1.0 + nonlinear * float(np.mean(state.current ** 2)),
                initial_scale)
            nxt = (2.0 * state.current
                   - state.previous * (1.0 - sigma * sub_dt)
                   - coef * stiffness_scale * state.biharmonic(state.current)
                   + 5.0 * sub_dt * state.laplacian(velocity, state._lap)) * damp_factor
            state.previous, state.current = state.current, nxt
        signal[n] = state.current[pi, pj]
    return signal
