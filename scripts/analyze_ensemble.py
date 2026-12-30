"""合奏描画のバランスを測定する。

パートごとの音量寄与（電力シェア）、役割ごとの合計、残響比、
楽器ごとの立ち上がり時間を表示する。役割バランスの有無を
--no-role-balance で切り替えて比較できる。
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import numpy as np

from pmsynth.ensemble import ROLES, EnsembleOptions, render_score
from pmsynth.instruments import INSTRUMENTS
from pmsynth.performance import PerformedNote, render_performed_note
from pmsynth.score import parse_musicxml

ROOT = Path(__file__).resolve().parent.parent


def rms(signal: np.ndarray) -> float:
    return float(np.sqrt(np.mean(signal ** 2)))


def analyze_score(path: Path, role_balance: bool) -> None:
    score = parse_musicxml(path)
    options = EnsembleOptions(role_balance=role_balance, collect_stems=True)
    mix, info = render_score(score, options)
    print(f"\n== {path.name} (role_balance={role_balance}) "
          f"players={info.players_total} voices={info.voices} "
          f"render={info.render_seconds:.1f}s "
          f"reverb/dry={info.reverb_ratio:.2f}")
    rows = []
    for name, stem in info.stems.items():
        rows.append((name, info.part_roles.get(name, "?"), rms(stem)))
    total_power = sum(level ** 2 for _, _, level in rows) or 1.0
    for name, role, level in sorted(rows, key=lambda r: -r[2]):
        print(f"   {name:24s} {ROLES[role].label_ja:6s} rms={level:.4f} "
              f"share={level ** 2 / total_power * 100:5.1f}%")
    role_power: dict[str, float] = {}
    for _, role, level in rows:
        role_power[role] = role_power.get(role, 0.0) + level ** 2
    summary = ", ".join(
        f"{ROLES[role].label_ja} {power / total_power * 100:.0f}%"
        for role, power in sorted(role_power.items(), key=lambda kv: -kv[1]))
    print(f"   役割別: {summary}")


def attack_table() -> None:
    print("\n== 立ち上がり（定常RMSの50%到達、mf、音域中央） ==")
    sample_rate = 44100
    for spec in INSTRUMENTS.values():
        if spec.core in ("percussion", "guitar"):
            continue
        midi = (spec.midi_low + spec.midi_high) // 2
        note = PerformedNote(instrument=spec.key, midi=midi, start_seconds=0,
                             duration_seconds=1.2, dynamic=0.58,
                             dynamic_end=0.58)
        signal = render_performed_note(spec, note, seed=3)
        window = int(0.01 * sample_rate)
        envelope = np.array([rms(signal[i:i + window])
                             for i in range(0, sample_rate, window)])
        steady = np.median(envelope[40:80])
        t50 = int(np.argmax(envelope > 0.5 * steady)) * 10
        print(f"   {spec.key:16s} t50={t50:3d}ms "
              f"onset補償={spec.onset_seconds * 1000:.0f}ms")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scores", nargs="*",
                        default=["scores/chorale.musicxml",
                                 "scores/march-fragment.musicxml",
                                 "scores/pops-fragment.musicxml"])
    parser.add_argument("--no-role-balance", action="store_true")
    parser.add_argument("--attack", action="store_true",
                        help="立ち上がり表も表示する")
    args = parser.parse_args()
    for name in args.scores:
        analyze_score(ROOT / name, role_balance=not args.no_role_balance)
    if args.attack:
        attack_table()


if __name__ == "__main__":
    main()
