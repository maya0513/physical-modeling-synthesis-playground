"""吹奏楽の合奏音源と較正図を生成する。

引数なし: examples/ensemble-*.wav と docs/figures/ensemble-*.png を作る。
引数あり: 任意のMusicXMLを描画する。
  python scripts/render_ensemble.py scores/chorale.musicxml out.wav [--single]
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import numpy as np

from pmsynth.audio import (concatenate_with_gaps, read_wav, write_wav,
                           write_wav_stereo)
from pmsynth.ensemble import EnsembleOptions, render_score
from pmsynth.instruments import (
    INSTRUMENTS,
    calibrate,
    render_guitar,
    render_guitar_chord,
    render_percussion,
)
from pmsynth.performance import PerformedNote, render_performed_note
from pmsynth.ensemble import _render_percussion_note
from pmsynth.score import parse_midi, parse_musicxml

ROOT = Path(__file__).resolve().parent.parent


def render_file(score_path: Path, out_path: Path, single: bool = False):
    score = (parse_midi(score_path) if score_path.suffix.lower() in (".mid", ".midi")
             else parse_musicxml(score_path))
    options = EnsembleOptions(players_scale=0 if single else 1.0,
                              collect_stems=True)
    mix, info = render_score(score, options)
    write_wav_stereo(out_path, mix)
    print(f"{out_path.name}: {info.duration_seconds:.1f}s, "
          f"players={info.players_total}, voices={info.voices}, "
          f"render={info.render_seconds:.1f}s, peak={info.peak_before_normalize:.2f}")
    for warning in info.warnings:
        print(f"  warning: {warning}")
    return info


def instrument_tour() -> np.ndarray:
    """持続音の全楽器を、同じ短いフレーズで順に鳴らす。"""
    signals = []
    for spec in INSTRUMENTS.values():
        if spec.core in ("percussion", "guitar"):
            continue
        center = (spec.midi_low + spec.midi_high) // 2
        phrase = np.zeros(int(2.6 * 44100))
        for index, offset in enumerate((0, 4, 7, 12)):
            note = PerformedNote(
                instrument=spec.key, midi=center + offset,
                start_seconds=index * 0.55, duration_seconds=0.55,
                dynamic=0.58, dynamic_end=0.72,
                slur_from_previous=index > 0, slur_to_next=index < 3)
            signal = render_performed_note(spec, note, seed=11 + index)
            start = int(index * 0.55 * 44100)
            end = min(phrase.size, start + signal.size)
            phrase[start:end] += signal[:end - start]
        signals.append(phrase)
        print(f"  {spec.key}")
    return concatenate_with_gaps(signals, gap_seconds=0.35)


def percussion_tour() -> np.ndarray:
    signals = []
    for spec in INSTRUMENTS.values():
        if spec.core != "percussion":
            continue
        midi = {"timpani": 50, "glockenspiel": 91, "xylophone": 79,
                "marimba": 65, "vibraphone": 72, "chimes": 72}.get(spec.key, 60)
        signals.append(render_percussion(spec, midi, 2.0, velocity=0.75, seed=5)
                       * spec.gain)
        print(f"  {spec.key}")
    return concatenate_with_gaps(signals, gap_seconds=0.35)


def techniques_tour() -> np.ndarray:
    """特殊奏法: ミュート、フラッター、グリッサンド、フォール、ロール。"""
    trumpet = INSTRUMENTS["trumpet"]
    signals = []
    base = dict(instrument="trumpet", midi=70, start_seconds=0.0,
                duration_seconds=1.2, dynamic=0.72, dynamic_end=0.72)
    signals.append(render_performed_note(
        trumpet, PerformedNote(**base), seed=3))
    signals.append(render_performed_note(
        trumpet, PerformedNote(**base, annotations={"mute": True}), seed=3))
    signals.append(render_performed_note(
        trumpet, PerformedNote(**base, annotations={"flutter": True}), seed=3))
    signals.append(render_performed_note(
        trumpet, PerformedNote(**base, annotations={"gliss": True},
                               gliss_to_midi=77), seed=3))
    signals.append(render_performed_note(
        trumpet, PerformedNote(**base, annotations={"fall": True}), seed=3))
    for key in ("snare_drum", "timpani"):
        spec = INSTRUMENTS[key]
        note = PerformedNote(instrument=key, midi=50, start_seconds=0.0,
                             duration_seconds=1.6, dynamic=0.45,
                             dynamic_end=0.88, annotations={"roll": True})
        signals.append(_render_percussion_note(spec, note, 44100, seed=9)
                       * spec.gain)
    return concatenate_with_gaps(signals, gap_seconds=0.35)


def guitar_tour() -> np.ndarray:
    """ギター単体: アコースティックのストローク、指弾きのアルペジオ、
    エレキのカッティング、エレキの単音リード、パームミュートの順。"""
    acoustic = INSTRUMENTS["acoustic_guitar"]
    electric = INSTRUMENTS["electric_guitar"]
    signals = []
    # アコースティックのストローク。開放弦を含むコードを下・上・下と弾く。
    strumming = np.zeros(int(3.2 * 44100))
    for index, (chord, upstroke, velocity) in enumerate((
            ([40, 47, 52, 56, 59, 64], False, 0.82),
            ([40, 47, 52, 56, 59, 64], True, 0.62),
            ([45, 52, 57, 61, 64], False, 0.78),
            ([43, 47, 50, 55, 59, 67], False, 0.86))):
        one = render_guitar_chord(
            acoustic, chord, 2.4, velocity=velocity, seed=5 + index,
            strum_seconds=0.016, upstroke=upstroke, excitation="pick")
        start = int(index * 0.62 * 44100)
        end = min(strumming.size, start + one.size)
        strumming[start:end] += one[:end - start]
    signals.append(strumming)
    # 指弾きのアルペジオ。低音を親指、高音を指で弾く想定。
    arpeggio = np.zeros(int(3.2 * 44100))
    for index, midi in enumerate((45, 52, 57, 60, 64, 60, 57, 52,
                                  43, 50, 55, 59, 62, 59, 55, 50)):
        one = render_guitar(acoustic, midi, 1.8, velocity=0.62,
                            seed=20 + index, excitation="finger")
        start = int(index * 0.19 * 44100)
        end = min(arpeggio.size, start + one.size)
        arpeggio[start:end] += one[:end - start]
    signals.append(arpeggio)
    # エレキのカッティング。押さえた弦の打撃音と、短いコードを交互に。
    cutting = np.zeros(int(2.8 * 44100))
    for eighth in range(16):
        start = int(eighth * 0.16 * 44100)
        if eighth % 4 == 2:
            one = render_guitar_chord(
                electric, [51, 55, 58, 63], 0.34, velocity=0.82,
                seed=40 + eighth, strum_seconds=0.007, drive=0.55)
        else:
            one = render_guitar(
                electric, 51, 0.22, velocity=0.68, seed=40 + eighth,
                mute=True, drive=0.55)
        end = min(cutting.size, start + one.size)
        cutting[start:end] += one[:end - start]
    signals.append(cutting)
    # エレキの単音リード。ネック側のピックアップで、少し歪ませる。
    lead = np.zeros(int(3.4 * 44100))
    for index, midi in enumerate((64, 67, 69, 71, 69, 67, 64, 62, 64)):
        one = render_guitar(
            electric, midi, 1.1, velocity=0.86, seed=60 + index,
            pickup="neck", drive=0.95, vibrato_cents=28.0)
        start = int(index * 0.34 * 44100)
        end = min(lead.size, start + one.size)
        lead[start:end] += one[:end - start]
    signals.append(lead)
    # パームミュートの低音ライン
    palm = np.zeros(int(2.4 * 44100))
    for index, midi in enumerate((40, 40, 47, 40, 52, 47, 40, 43,
                                  40, 40, 47, 50)):
        one = render_guitar(electric, midi, 0.55, velocity=0.84,
                            seed=80 + index, palm_mute=True, drive=0.8)
        start = int(index * 0.19 * 44100)
        end = min(palm.size, start + one.size)
        palm[start:end] += one[:end - start]
    signals.append(palm)
    return concatenate_with_gaps(signals, gap_seconds=0.45)


def balance_figure(path: Path, infos: dict) -> None:
    """役割ごとの音量寄与（電力シェア）の図。"""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    from pmsynth.ensemble import ROLES

    role_order = ["melody", "counter", "bass", "rhythm", "hit", "harmony"]
    labels = [ROLES[role].label_ja for role in role_order]
    fig, ax = plt.subplots(figsize=(10, 4.5))
    x = np.arange(len(infos))
    bottom = np.zeros(len(infos))
    for role, label in zip(role_order, labels):
        shares = []
        for info in infos.values():
            total = sum(float(np.mean(stem ** 2))
                        for stem in info.stems.values()) or 1.0
            power = sum(float(np.mean(stem ** 2))
                        for name, stem in info.stems.items()
                        if info.part_roles.get(name) == role)
            shares.append(power / total * 100)
        ax.bar(x, shares, bottom=bottom, label=role)
        bottom += np.array(shares)
    ax.set_xticks(x, list(infos.keys()))
    ax.set_ylabel("power share (%)")
    ax.set_title("role balance (dry stems)")
    ax.legend(ncol=6, fontsize=8)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    print(path.name)


def calibration_figure(path: Path) -> None:
    """音高誤差と明るさの較正図。楽器×強弱（音域の中央）。"""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    sustained = [s for s in INSTRUMENTS.values()
                 if s.core not in ("percussion", "guitar")]
    dynamics = [0.18, 0.32, 0.45, 0.58, 0.72, 0.88]
    cents = np.zeros((len(sustained), len(dynamics)))
    centroid = np.zeros_like(cents)
    for row, spec in enumerate(sustained):
        midi = (spec.midi_low + spec.midi_high) // 2
        for col, result in enumerate(calibrate(spec, [midi], dynamics, duration=0.7)):
            cents[row, col] = result["cents_error"] or 0.0
            centroid[row, col] = result["centroid_ratio"]
    labels = [s.key for s in sustained]
    fig, axes = plt.subplots(1, 2, figsize=(11, 6), sharey=True)
    image = axes[0].imshow(cents, aspect="auto", cmap="RdBu_r", vmin=-50, vmax=50)
    axes[0].set_title("pitch error (cents)")
    fig.colorbar(image, ax=axes[0], shrink=0.8)
    image = axes[1].imshow(centroid, aspect="auto", cmap="viridis", vmin=0, vmax=8)
    axes[1].set_title("spectral centroid / fundamental")
    fig.colorbar(image, ax=axes[1], shrink=0.8)
    for ax in axes:
        ax.set_xticks(range(len(dynamics)), [str(d) for d in dynamics])
        ax.set_xlabel("dynamic level")
    axes[0].set_yticks(range(len(labels)), labels)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    print(f"{path.name}: max |cents| = {np.max(np.abs(cents)):.0f}")


def spectrogram_figure(path: Path) -> None:
    import wave

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(3, 1, figsize=(11, 8), sharex=False)
    for ax, name in zip(axes, ("ensemble-chorale", "ensemble-march-fragment",
                               "ensemble-pops-fragment")):
        with wave.open(str(ROOT / "examples" / f"{name}.wav")) as wav:
            sr = wav.getframerate()
            data = np.frombuffer(wav.readframes(wav.getnframes()),
                                 dtype="<i2").reshape(-1, 2) / 32768.0
        ax.specgram(data.mean(axis=1), NFFT=2048, Fs=sr, noverlap=1024,
                    cmap="magma", vmin=-110, vmax=-25)
        ax.set_ylim(0, 8000)
        ax.set_title(name)
        ax.set_xlabel("seconds")
        ax.set_ylabel("Hz")
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    print(path.name)


def main() -> None:
    if len(sys.argv) >= 3:
        render_file(Path(sys.argv[1]), Path(sys.argv[2]),
                    single="--single" in sys.argv)
        return
    started = time.perf_counter()
    examples = ROOT / "examples"
    infos = {}
    infos["chorale"] = render_file(
        ROOT / "scores/chorale.musicxml", examples / "ensemble-chorale.wav")
    render_file(ROOT / "scores/chorale.musicxml",
                examples / "ensemble-chorale-single.wav", single=True)
    infos["march"] = render_file(
        ROOT / "scores/march-fragment.musicxml",
        examples / "ensemble-march-fragment.wav")
    infos["pops"] = render_file(
        ROOT / "scores/pops-fragment.musicxml",
        examples / "ensemble-pops-fragment.wav")
    guitar = guitar_tour()
    write_wav(examples / "ensemble-guitar.wav", guitar)
    print("ensemble-guitar.wav")
    before_path = examples / "ensemble-guitar-before.wav"
    if before_path.exists():
        before, _sr = read_wav(before_path)
        write_wav(examples / "ensemble-guitar-ab.wav",
                  concatenate_with_gaps([before, guitar], gap_seconds=0.8))
        print("ensemble-guitar-ab.wav")
    balance_figure(ROOT / "docs/figures/ensemble-balance.png", infos)
    write_wav(examples / "ensemble-instruments.wav", instrument_tour())
    print("ensemble-instruments.wav")
    write_wav(examples / "ensemble-percussion.wav", percussion_tour())
    print("ensemble-percussion.wav")
    write_wav(examples / "ensemble-techniques.wav", techniques_tour())
    print("ensemble-techniques.wav")
    calibration_figure(ROOT / "docs/figures/ensemble-calibration.png")
    spectrogram_figure(ROOT / "docs/figures/ensemble-spectrograms.png")
    print(f"total {time.perf_counter() - started:.1f}s")


if __name__ == "__main__":
    main()
