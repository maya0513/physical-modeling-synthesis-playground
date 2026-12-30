"""全モデルの代表設定を測定して表で表示する。"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from pmsynth import (  # noqa: E402
    bowed_string,
    clarinet,
    fdtd_membrane,
    fdtd_plate,
    flute,
    karplus_strong,
    mass_spring_membrane,
    mass_spring_string,
    modal_synthesis,
)
from pmsynth.analysis import measure  # noqa: E402


def main() -> None:
    cases = [
        ("karplus-strong", karplus_strong(220.0, duration=2.0), 220.0),
        ("modal bar", modal_synthesis(220.0, duration=2.0, model="bar"), 220.0),
        ("modal membrane", modal_synthesis(196.0, duration=2.0, model="membrane"), 196.0),
        ("modal bell (hum)", modal_synthesis(220.0, duration=2.0, model="bell"), 110.0),
        ("clarinet", clarinet(220.0, duration=2.0), 220.0),
        ("flute", flute(440.0, duration=2.0), 440.0),
        ("bowed string", bowed_string(220.0, duration=2.0), 220.0),
        ("mass-spring string", mass_spring_string(220.0, duration=2.0), 220.0),
        ("mass-spring membrane", mass_spring_membrane(196.0, duration=2.0), 196.0),
        ("fdtd membrane", fdtd_membrane(196.0, duration=2.0), 196.0),
        ("fdtd plate", fdtd_plate(220.0, duration=2.0), 220.0),
    ]
    print(f"{'model':22s} {'peak':>6s} {'rms':>7s} {'peak Hz':>9s} "
          f"{'cents':>7s} {'centroid':>9s} {'T60 est':>8s}")
    for name, signal, target in cases:
        m = measure(signal, target_freq=target)
        t60 = "inf" if m["decay_t60"] == float("inf") else f"{m['decay_t60']:.2f}"
        print(f"{name:22s} {m['peak']:6.3f} {m['rms']:7.4f} "
              f"{m['peak_freq']:9.1f} {m['cents_error']:+7.0f} "
              f"{m['centroid']:9.0f} {t60:>8s}")


if __name__ == "__main__":
    main()
