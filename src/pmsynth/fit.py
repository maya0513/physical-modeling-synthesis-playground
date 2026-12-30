"""微分可能なモーダル適合。

出典: Lee et al. (NeurIPS 2024) の微分可能モーダル合成の考え方を、
ニューラルネットなしで最小化したもの。減衰正弦波の和はパラメータに
ついて微分できるので、目標音との二乗誤差を勾配で直接下げる。
"""

from __future__ import annotations

import numpy as np

from .audio import SAMPLE_RATE


def render_modes(freqs: np.ndarray, t60s: np.ndarray, amps: np.ndarray,
                 duration: float, sample_rate: int = SAMPLE_RATE) -> np.ndarray:
    """モードの組を減衰正弦波の和として描画する。"""
    t = np.arange(int(duration * sample_rate)) / sample_rate
    alphas = np.log(1000.0) / np.asarray(t60s, dtype=np.float64)
    params = np.column_stack([freqs, alphas, amps])
    return _render(params, t)


def _render(params: np.ndarray, t: np.ndarray) -> np.ndarray:
    """params は (モード数, 3) で、各行が [周波数, 減衰率alpha, 振幅]。"""
    freqs, alphas, amps = params[:, 0], params[:, 1], params[:, 2]
    return np.sum(
        amps[:, None] * np.exp(-alphas[:, None] * t[None, :])
        * np.sin(2.0 * np.pi * freqs[:, None] * t[None, :]),
        axis=0,
    )


def _loss_and_grad(params: np.ndarray, target: np.ndarray,
                   t: np.ndarray) -> tuple[float, np.ndarray]:
    freqs, alphas, amps = params[:, 0], params[:, 1], params[:, 2]
    decay = np.exp(-alphas[:, None] * t[None, :])
    phase = 2.0 * np.pi * freqs[:, None] * t[None, :]
    sine, cosine = np.sin(phase), np.cos(phase)
    residual = np.sum(amps[:, None] * decay * sine, axis=0) - target
    loss = float(np.mean(residual ** 2))
    scale = 2.0 / residual.size
    grad = np.empty_like(params)
    grad[:, 0] = scale * np.sum(
        residual[None, :] * amps[:, None] * decay * cosine
        * (2.0 * np.pi * t[None, :]), axis=1)
    grad[:, 1] = scale * np.sum(
        residual[None, :] * amps[:, None] * decay * sine * (-t[None, :]), axis=1)
    grad[:, 2] = scale * np.sum(residual[None, :] * decay * sine, axis=1)
    return loss, grad


def fit_modal(target: np.ndarray, initial_freqs: np.ndarray,
              initial_t60s: np.ndarray, initial_amps: np.ndarray,
              sample_rate: int = SAMPLE_RATE, steps: int = 600,
              learning_rate: float = 0.02) -> dict:
    """Adamでモードの周波数・減衰・振幅を目標音に合わせる。

    周波数と減衰率は対数領域で更新し、正の値を保つ。
    戻り値には適合後のパラメータ、損失の履歴、描画結果が入る。
    """
    t = np.arange(target.size) / sample_rate
    # 対数領域のパラメータ: [log周波数, log減衰率, 振幅]
    theta = np.column_stack([
        np.log(initial_freqs),
        np.log(np.log(1000.0) / np.asarray(initial_t60s, dtype=np.float64)),
        np.asarray(initial_amps, dtype=np.float64),
    ])
    m = np.zeros_like(theta)
    v = np.zeros_like(theta)
    beta1, beta2, eps = 0.9, 0.999, 1e-8
    losses: list[float] = []
    for step in range(1, steps + 1):
        params = np.column_stack([np.exp(theta[:, 0]), np.exp(theta[:, 1]), theta[:, 2]])
        loss, grad = _loss_and_grad(params, target, t)
        losses.append(loss)
        # 対数領域への変換: d/dlog(x) = x * d/dx
        grad_theta = grad.copy()
        grad_theta[:, 0] *= params[:, 0]
        grad_theta[:, 1] *= params[:, 1]
        m = beta1 * m + (1.0 - beta1) * grad_theta
        v = beta2 * v + (1.0 - beta2) * grad_theta ** 2
        m_hat = m / (1.0 - beta1 ** step)
        v_hat = v / (1.0 - beta2 ** step)
        theta -= learning_rate * m_hat / (np.sqrt(v_hat) + eps)

    params = np.column_stack([np.exp(theta[:, 0]), np.exp(theta[:, 1]), theta[:, 2]])
    final_loss, _ = _loss_and_grad(params, target, t)
    losses.append(final_loss)
    return {
        "freqs": params[:, 0],
        "t60s": np.log(1000.0) / params[:, 1],
        "amps": params[:, 2],
        "losses": np.array(losses),
        "rendered": _render(params, t),
    }
