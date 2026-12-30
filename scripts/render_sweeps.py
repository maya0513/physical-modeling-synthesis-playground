"""パラメータ掃引の音源を examples/sweeps/ に生成する（gitignore対象）。

各掃引は、値を変えた音を無音をはさんでつないだ1ファイルにする。
ファイル名と値の対応は examples/sweeps/index.md に書く。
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
    fdtd_plate,
    karplus_strong,
    mass_spring_string,
    modal_synthesis,
    write_wav,
)

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "examples" / "sweeps"


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    index: list[str] = ["# パラメータ掃引の索引", "",
                        "各ファイルは、値を小さい順に変えた音を無音をはさんでつないだもの。", ""]

    sweeps: list[tuple[str, str, list]] = [
        ("karplus-pick-position.wav", "pick_position = 0.1, 0.2, 0.3, 0.5",
         [karplus_strong(220.0, duration=1.5, pick_position=p)
          for p in [0.1, 0.2, 0.3, 0.5]]),
        ("karplus-brightness.wav", "brightness = 0.0, 0.33, 0.66, 1.0",
         [karplus_strong(220.0, duration=1.5, brightness=b)
          for b in [0.0, 0.33, 0.66, 1.0]]),
        ("modal-strike-position.wav", "bar strike_position = 0.1, 0.25, 0.4, 0.5",
         [modal_synthesis(220.0, duration=1.5, model="bar", strike_position=s)
          for s in [0.1, 0.25, 0.4, 0.5]]),
        ("modal-inharmonicity.wav", "string inharmonicity B = 0, 0.0002, 0.001, 0.004 (110Hz)",
         [modal_synthesis(110.0, duration=2.0, model="string", inharmonicity=b)
          for b in [0.0, 0.0002, 0.001, 0.004]]),
        ("clarinet-breath-pressure.wav", "breath_pressure = 0.35, 0.45, 0.55, 0.65",
         [clarinet(220.0, duration=1.5, breath_pressure=p)
          for p in [0.35, 0.45, 0.55, 0.65]]),
        ("clarinet-reed-stiffness.wav", "reed_stiffness = 0.5, 1.0, 1.5, 2.0",
         [clarinet(220.0, duration=1.5, reed_stiffness=r)
          for r in [0.5, 1.0, 1.5, 2.0]]),
        ("bowed-force.wav", "bow_force = 0.4, 0.7, 1.0, 1.4",
         [bowed_string(220.0, duration=1.5, bow_force=f)
          for f in [0.4, 0.7, 1.0, 1.4]]),
        ("bowed-velocity.wav", "bow_velocity = 0.2, 0.35, 0.5, 0.7",
         [bowed_string(220.0, duration=1.5, bow_velocity=v)
          for v in [0.2, 0.35, 0.5, 0.7]]),
        ("mass-spring-nonlinearity.wav", "nonlinearity = 0, 0.1, 0.5, 2.0",
         [mass_spring_string(220.0, duration=1.5, nonlinearity=a,
                             mallet_hardness=0.9)
          for a in [0.0, 0.1, 0.5, 2.0]]),
        ("fdtd-plate-strike.wav", "plate strike = (0.2,0.2), (0.35,0.4), (0.5,0.5)",
         [fdtd_plate(220.0, duration=1.5, strike=s)
          for s in [(0.2, 0.2), (0.35, 0.4), (0.5, 0.5)]]),
    ]
    for name, description, signals in sweeps:
        write_wav(OUT / name, concatenate_with_gaps(signals, gap_seconds=0.3))
        index.append(f"- `{name}`: {description}")
        print(f"wrote examples/sweeps/{name}")
    (OUT / "index.md").write_text("\n".join(index) + "\n", encoding="utf-8")
    print("wrote examples/sweeps/index.md")


if __name__ == "__main__":
    main()
