"""図を docs/figures/ に生成する。

スペクトログラムは examples/ のWAVを読む（先に render_examples が必要）。
掃引図と適合図はここで計算する。
"""

from __future__ import annotations

import sys
from pathlib import Path

import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from scipy.signal import spectrogram  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from pmsynth import bowed_string, clarinet, karplus_strong  # noqa: E402
from pmsynth.analysis import peak_frequency, spectral_centroid  # noqa: E402
from pmsynth.audio import read_wav  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
FIGURES = ROOT / "docs" / "figures"
EXAMPLES = ROOT / "examples"
SR = 44100

plt.rcParams.update({
    "font.size": 9,
    "axes.titlesize": 10,
    "figure.dpi": 130,
})


def spectrograms() -> None:
    panels = [
        ("karplus-pluck-220.wav", "Karplus-Strong 220Hz"),
        ("modal-bar-220.wav", "Modal bar 220Hz"),
        ("modal-bell-220.wav", "Modal bell (prime 220Hz)"),
        ("waveguide-clarinet-220.wav", "Waveguide clarinet 220Hz"),
        ("waveguide-flute-440.wav", "Waveguide flute 440Hz"),
        ("waveguide-bowed-220.wav", "Waveguide bowed 220Hz"),
        ("mass-spring-string-220.wav", "Mass-spring string 220Hz"),
        ("fdtd-plate-220.wav", "FDTD plate 220Hz"),
    ]
    fig, axes = plt.subplots(2, 4, figsize=(11, 5.2), sharex=True, sharey=True)
    for ax, (name, title) in zip(axes.flat, panels):
        signal, rate = read_wav(EXAMPLES / name)
        freqs, times, power = spectrogram(
            signal, rate, nperseg=2048, noverlap=1536)
        db = 10.0 * np.log10(power + 1e-12)
        ax.pcolormesh(times, freqs, db, vmin=-90, vmax=-20,
                      shading="auto", cmap="magma")
        ax.set_ylim(0, 4000)
        ax.set_xlim(0, 3)
        ax.set_title(title)
    for ax in axes[-1]:
        ax.set_xlabel("time [s]")
    for ax in axes[:, 0]:
        ax.set_ylabel("frequency [Hz]")
    fig.tight_layout()
    fig.savefig(FIGURES / "spectrograms.png")
    plt.close(fig)
    print("wrote docs/figures/spectrograms.png")


def karplus_sweeps() -> None:
    picks = [0.1, 0.2, 0.3, 0.4, 0.5]
    brightness = [0.0, 0.25, 0.5, 0.75, 1.0]
    fig, axes = plt.subplots(1, 2, figsize=(9, 3.4))
    for pick in picks:
        y = karplus_strong(220.0, duration=1.0, pick_position=pick,
                           brightness=0.7)
        freqs = np.fft.rfftfreq(y.size, 1.0 / SR)
        mag = np.abs(np.fft.rfft(y * np.hanning(y.size)))
        axes[0].semilogy(freqs, mag / mag.max(), label=f"pick={pick}")
    axes[0].set_xlim(0, 2000)
    axes[0].set_xlabel("frequency [Hz]")
    axes[0].set_ylabel("magnitude (normalized)")
    axes[0].set_title("Karplus-Strong: pick position")
    axes[0].legend(fontsize=8)
    centroids = [
        spectral_centroid(karplus_strong(220.0, duration=1.5, brightness=b),
                          SR, start=0.05, seconds=0.5)
        for b in brightness
    ]
    axes[1].plot(brightness, centroids, marker="o")
    axes[1].set_xlabel("brightness")
    axes[1].set_ylabel("spectral centroid [Hz]")
    axes[1].set_title("Karplus-Strong: brightness")
    axes[1].grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(FIGURES / "karplus-sweeps.png")
    plt.close(fig)
    print("wrote docs/figures/karplus-sweeps.png")


def sustained_maps() -> None:
    """息圧・弓圧の範囲で、狙った音高で発振するかを地図にする。"""
    breaths = [0.3, 0.4, 0.5, 0.6, 0.7]
    reeds = [0.5, 1.0, 1.5, 2.0]
    clarinet_error = np.zeros((len(reeds), len(breaths)))
    for i, reed in enumerate(reeds):
        for j, breath in enumerate(breaths):
            y = clarinet(220.0, duration=1.2, breath_pressure=breath,
                         reed_stiffness=reed)
            peak = peak_frequency(y, SR, start=0.4, seconds=0.6)
            clarinet_error[i, j] = abs(1200.0 * np.log2(peak / 220.0))

    forces = [0.3, 0.6, 1.0, 1.4, 1.8]
    velocities = [0.15, 0.3, 0.5, 0.7]
    bowed_error = np.zeros((len(velocities), len(forces)))
    for i, velocity in enumerate(velocities):
        for j, force in enumerate(forces):
            y = bowed_string(220.0, duration=1.2, bow_velocity=velocity,
                             bow_force=force)
            peak = peak_frequency(y, SR, start=0.4, seconds=0.6)
            bowed_error[i, j] = abs(1200.0 * np.log2(peak / 220.0))

    fig, axes = plt.subplots(1, 2, figsize=(9, 3.6))
    for ax, data, xs, ys, xlabel, ylabel, title in [
        (axes[0], clarinet_error, breaths, reeds,
         "breath pressure", "reed stiffness", "Clarinet pitch error [cents]"),
        (axes[1], bowed_error, forces, velocities,
         "bow force", "bow velocity", "Bowed string pitch error [cents]"),
    ]:
        image = ax.imshow(np.clip(data, 0, 600), origin="lower",
                          aspect="auto", cmap="viridis_r", vmin=0, vmax=600)
        ax.set_xticks(range(len(xs)), [str(x) for x in xs])
        ax.set_yticks(range(len(ys)), [str(y) for y in ys])
        ax.set_xlabel(xlabel)
        ax.set_ylabel(ylabel)
        ax.set_title(title)
        for i in range(data.shape[0]):
            for j in range(data.shape[1]):
                ax.text(j, i, f"{data[i, j]:.0f}", ha="center", va="center",
                        fontsize=7, color="white")
        fig.colorbar(image, ax=ax, shrink=0.85)
    fig.tight_layout()
    fig.savefig(FIGURES / "sustained-maps.png")
    plt.close(fig)
    print("wrote docs/figures/sustained-maps.png")


def fit_figure() -> None:
    data = np.load(ROOT / ".local" / "fit_result.npz")
    losses, target, rendered = data["losses"], data["target"], data["rendered"]
    fig, axes = plt.subplots(1, 2, figsize=(9, 3.4))
    axes[0].semilogy(losses)
    axes[0].set_xlabel("step")
    axes[0].set_ylabel("mean squared error")
    axes[0].set_title("Differentiable modal fit: loss")
    axes[0].grid(alpha=0.3)
    for signal, label in [(target, "target"), (rendered, "fitted")]:
        freqs = np.fft.rfftfreq(signal.size, 1.0 / SR)
        mag = np.abs(np.fft.rfft(signal * np.hanning(signal.size)))
        axes[1].semilogy(freqs, mag / mag.max(), label=label, alpha=0.8)
    axes[1].set_xlim(0, 3500)
    axes[1].set_xlabel("frequency [Hz]")
    axes[1].set_ylabel("magnitude (normalized)")
    axes[1].set_title("Target vs fitted spectrum")
    axes[1].legend()
    fig.tight_layout()
    fig.savefig(FIGURES / "modal-fit.png")
    plt.close(fig)
    print("wrote docs/figures/modal-fit.png")


def main() -> None:
    FIGURES.mkdir(parents=True, exist_ok=True)
    spectrograms()
    karplus_sweeps()
    sustained_maps()
    fit_figure()


if __name__ == "__main__":
    main()
