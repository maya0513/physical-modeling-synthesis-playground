#!/usr/bin/env python3
"""今使える全ての音源で、ドレミファソラシドを別々に鳴らす。

音源は、Csound / ChucK / Faust / SuperCollider の既製楽器、
OpenHornの管楽器、MuseScore General（録音音源）の編成パート。
ファイル名は examples/scale/<音源名>-scale.wav。

使い方: python3 scripts/render_scale.py
"""

import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import render_openhorn
import render_trials
from render_ensemble import (OUT, SOUNDFONTS, Piece, read_wav_stereo,
                             wind_parts, write_midi, write_wav_stereo)

SCALE = [60, 62, 64, 65, 67, 69, 71, 72]  # ドレミファソラシド（C4から）
DURS = [0.6] * 7 + [1.4]


def render_trials_scale(work: Path, failures: list[str]) -> None:
    render_trials.NOTES = SCALE
    render_trials.DURS = DURS
    original_finish = render_trials.finish
    render_trials.finish = lambda name, samples, f: original_finish(
        f"{name}-scale", samples, f)
    try:
        for key, (command, renderer) in render_trials.RENDERERS.items():
            print(f"[{key}]", flush=True)
            renderer(work, failures)
    finally:
        render_trials.finish = original_finish


def render_openhorn_scale(work: Path) -> None:
    for name, (model_file, plain_id) in render_openhorn.MODELS.items():
        events: list[list[float]] = []
        t = 0.1
        for note, dur in zip(SCALE, DURS):
            events.append([t, 144, note, 100])
            events.append([t, 255, 0])
            steps = int(dur / 0.04)
            for i in range(steps):
                events.append([t + i * 0.04, 176, 2,
                               int(20 + 85 * min(1.0, i / 3))])
            events.append([t + dur - 0.03, 176, 2, 0])
            events.append([t + dur, 255, 1])
            events.append([t + dur, 128, note, 0])
            t += dur
        mono = render_openhorn.replay(model_file, plain_id, events, work,
                                      f"scale-{name}")
        write_wav_stereo(OUT / f"openhorn-{name}-scale.wav",
                         [(v, v) for v in mono])


def render_musescore_scale(work: Path) -> None:
    soundfont = next((s for s in SOUNDFONTS if Path(s).exists()), None)
    if soundfont is None:
        raise RuntimeError("録音音源（SoundFont）が見つからない")
    for name, part in wind_parts().items():
        if name == "percussion":
            continue
        piece = Piece("scale", tempo=100, beats=9, parts={name: part})
        beat = 0.0
        for note, dur in zip(SCALE, DURS):
            piece.add(name, beat, dur * 100 / 60, note, 0.9)
            beat += dur * 100 / 60
        midi = work / f"musescore-{name}.mid"
        write_midi(piece, midi)
        raw = work / f"musescore-{name}-raw.wav"
        result = subprocess.run(
            ["fluidsynth", "-ni", "-F", str(raw), "-r", "44100",
             soundfont, str(midi)],
            capture_output=True, text=True, timeout=300)
        if result.returncode != 0 or not raw.exists():
            raise RuntimeError(f"musescore {name}: fluidsynth失敗")
        write_wav_stereo(OUT / f"musescore-{name}-scale.wav",
                         read_wav_stereo(raw))


def main() -> int:
    failures: list[str] = []
    with tempfile.TemporaryDirectory(prefix="scale-") as tmp:
        work = Path(tmp)
        render_trials_scale(work, failures)
        print("[openhorn]", flush=True)
        render_openhorn_scale(work)
        print("[musescore]", flush=True)
        render_musescore_scale(work)
    if failures:
        print("\n鳴らせなかったもの:")
        for failure in failures:
            print(f"  - {failure}")
        return 1
    print("\n全部鳴らせた")
    return 0


if __name__ == "__main__":
    sys.exit(main())
