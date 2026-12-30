"""聴き比べ用の代表音源を examples/ に生成する。

ファイル名は「方式-内容.wav」でそろえる。聴く順番と各音の説明は
docs/listening.md が索引になる。
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from pmsynth import (  # noqa: E402
    bowed_string,
    clarinet,
    concatenate_with_gaps,
    fdtd_membrane,
    fdtd_plate,
    fit_modal,
    flute,
    karplus_strong,
    mass_spring_membrane,
    mass_spring_string,
    midi_to_freq,
    modal_synthesis,
    mode_table,
    render_modes,
    write_wav,
)

ROOT = Path(__file__).resolve().parent.parent
EXAMPLES = ROOT / "examples"


def melody(render, midis, note_seconds=0.55):
    """単音を並べて短い旋律にする。減衰音向けに重ねて混ぜる。"""
    total = int((len(midis) * note_seconds + 2.0) * 44100)
    out = np.zeros(total)
    for i, midi in enumerate(midis):
        note = render(midi_to_freq(midi))
        start = int(i * note_seconds * 44100)
        end = min(total, start + note.size)
        out[start:end] += note[:end - start]
    return out


def main() -> None:
    examples: dict[str, np.ndarray] = {}

    # Karplus-Strong
    examples["karplus-pluck-220.wav"] = karplus_strong(220.0, brightness=0.6)
    examples["karplus-pick-center-220.wav"] = karplus_strong(
        220.0, brightness=0.6, pick_position=0.5)
    examples["karplus-noise-bright-220.wav"] = karplus_strong(
        220.0, brightness=0.9, excitation="noise")
    examples["karplus-melody.wav"] = melody(
        lambda f: karplus_strong(f, duration=2.0, brightness=0.65),
        [57, 60, 64, 69, 64, 60, 57])

    # モーダル合成
    for model in ["string", "bar", "membrane", "plate",
                  "tube_open", "tube_closed", "bell"]:
        freq = 196.0 if model == "membrane" else 220.0
        examples[f"modal-{model.replace('_', '-')}-{int(freq)}.wav"] = \
            modal_synthesis(freq, model=model)
    examples["modal-string-inharmonic-110.wav"] = modal_synthesis(
        110.0, model="string", inharmonicity=0.001, t60=4.0)
    examples["modal-bar-melody.wav"] = melody(
        lambda f: modal_synthesis(f, duration=2.0, model="bar"),
        [69, 72, 76, 81, 76, 72, 69])

    # 導波管の持続音
    examples["waveguide-clarinet-220.wav"] = clarinet(220.0)
    examples["waveguide-clarinet-breath-swell.wav"] = clarinet(
        220.0, duration=4.0,
        breath_pressure=np.concatenate([
            np.linspace(0.32, 0.62, 40), np.linspace(0.62, 0.36, 40)]))
    examples["waveguide-flute-440.wav"] = flute(440.0)
    examples["waveguide-bowed-220.wav"] = bowed_string(220.0)
    examples["waveguide-bowed-force-curve.wav"] = bowed_string(
        220.0, duration=4.0,
        bow_force=np.concatenate([
            np.linspace(0.6, 1.4, 40), np.linspace(1.4, 0.7, 40)]))

    # 質量・ばね
    examples["mass-spring-string-220.wav"] = mass_spring_string(220.0)
    examples["mass-spring-string-nonlinear-220.wav"] = mass_spring_string(
        220.0, nonlinearity=1.0, mallet_hardness=0.9)
    examples["mass-spring-membrane-196.wav"] = mass_spring_membrane(196.0)

    # 有限差分
    examples["fdtd-membrane-196.wav"] = fdtd_membrane(196.0)
    examples["fdtd-plate-220.wav"] = fdtd_plate(220.0)
    examples["fdtd-plate-nonlinear-220.wav"] = fdtd_plate(220.0, nonlinear=50.0)

    # 微分可能なモーダル適合: 目標音と、初期値をずらして合わせた音
    freqs, gains = mode_table("bar", 220.0)
    target = modal_synthesis(220.0, duration=1.5, model="bar", t60=2.5)
    result = fit_modal(target[:int(0.75 * 44100):2], freqs * 1.02,
                       np.full(freqs.shape, 2.0), gains,
                       sample_rate=22050, steps=1500, learning_rate=0.005)
    examples["fit-target-bar-220.wav"] = target
    fitted = render_modes(result["freqs"], result["t60s"], result["amps"],
                          duration=1.5)
    examples["fit-fitted-bar-220.wav"] = fitted
    local = ROOT / ".local"
    local.mkdir(exist_ok=True)
    np.savez(local / "fit_result.npz", losses=result["losses"],
             freqs=result["freqs"], true_freqs=freqs,
             t60s=result["t60s"], target=target,
             rendered=fitted)

    for name, signal in examples.items():
        write_wav(EXAMPLES / name, signal)
        print(f"wrote examples/{name}")

    # 聴き比べツアー: 方式の違いが分かる順に代表音をつなぐ
    tour_order = [
        "karplus-pluck-220.wav", "modal-bar-220.wav", "modal-bell-220.wav",
        "waveguide-clarinet-220.wav", "waveguide-flute-440.wav",
        "waveguide-bowed-220.wav", "mass-spring-string-220.wav",
        "fdtd-membrane-196.wav", "fdtd-plate-220.wav",
    ]
    write_wav(EXAMPLES / "tour.wav",
              concatenate_with_gaps([examples[name] for name in tour_order]))
    print("wrote examples/tour.wav")


if __name__ == "__main__":
    main()
