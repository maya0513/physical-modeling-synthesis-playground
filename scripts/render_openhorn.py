#!/usr/bin/env python3
"""OpenHornの既製楽器で合奏を組み立てる接着剤。

OpenHornは管楽器の物理モデル集（Apache-2.0）。取得物は .local/openhorn
に置き、gitには入れない。ここで書くのは、試験曲の音符を「息の強さ」の
列へ翻訳することと、人数分のばらつき、左右の位置、音量の混ぜ方だけ。
音そのものは作らない。

足りない楽器: ファゴット、ユーフォニアム、打楽器、マリンバ、ギター。
バスクラリネットはバリトンサックス、ユーフォニアムはトロンボーンで
代用する。打楽器とギターとマリンバは入れていない（docs/ensemble.md）。

使い方: python3 scripts/render_openhorn.py
前提: .local/openhorn があり、miseで入れたcargoでreplayを組み立て済み。
"""

import json
import math
import random
import struct
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from render_ensemble import PIECES, SR, Piece, write_wav_stereo

ROOT = Path(__file__).resolve().parent.parent
OPENHORN = ROOT / ".local" / "openhorn" / "rt"
REPLAY = OPENHORN / "target" / "release" / "replay"
OUT = ROOT / "examples" / "scale"

# パート -> (モデルファイル, アプリでの楽器の名前)
MODELS = {
    "flute": ("flute_v3.json", "flute"),
    "oboe": ("oboe_v1.json", "oboe"),
    "clarinet": ("clarinet_v2.json", "clarinet"),
    "bass-clarinet": ("baritone_v5.json", "baritone"),   # 代用
    "alto-sax": ("alto_v29.json", "alto"),
    "tenor-sax": ("tenor_v13.json", "tenor"),
    "trumpet": ("trumpet_v3.json", "trumpet"),
    "horn": ("horn_v3.json", "horn"),
    "trombone": ("trombone_v3.json", "trombone"),
    "euphonium": ("trombone_v3.json", "trombone"),       # 代用
    "tuba": ("tuba_v3.json", "tuba"),
}

ROLE_JITTER_MS = {"melody": 4.0, "harmony": 7.0, "bass": 3.0,
                  "rhythm": 2.5, "hit": 3.0}
ROLE_VIBRATO = {"melody": 14.0, "harmony": 8.0, "bass": 0.0,
                "rhythm": 0.0, "hit": 5.0}  # セント（半音の100分の1）


def take_events(piece: Piece, part_name: str, player: int,
                rng: random.Random) -> list[list[float]]:
    """1人分の演奏を、OpenHornの入力形式（時刻とMIDIの列）に翻訳する。

    息の強さはCC2、音程の揺れはピッチベンドで渡す。舌の動きは
    [時刻, 255, 1/0] の形で渡す。
    """
    part = piece.parts[part_name]
    sec_per_beat = 60.0 / piece.tempo
    cents = rng.gauss(0, 4.0) if part.players > 1 else 0.0
    vib_rate = rng.uniform(4.8, 5.6)
    events: list[list[float]] = []
    for ev in piece.events:
        if ev.part != part_name:
            continue
        jitter = rng.gauss(0, ROLE_JITTER_MS[part.role]) / 1000.0
        start = max(0.05, ev.start * sec_per_beat + jitter)
        dur = ev.dur * sec_per_beat
        end = start + dur
        breath_peak = min(127.0, 30 + 85 * ev.velocity)
        events.append([start, 144, ev.midi, 100])          # 音の始まり
        events.append([start, 255, 0])                     # 舌を離す
        # 息の列: 立ち上がり、持続（ビブラート付き）、終わりの引き
        t = start
        while t < end:
            frac = (t - start) / max(dur, 0.01)
            attack = min(1.0, (t - start) / 0.06)
            release = min(1.0, max(0.0, (end - t) / 0.09))
            vib = 1.0 + 0.05 * math.sin(2 * math.pi * vib_rate * t) \
                * min(1.0, max(0.0, frac - 0.25) * 2)
            breath = breath_peak * attack * release * vib
            events.append([round(t, 4), 176, 2, int(max(0, min(127, breath)))])
            # 音程の揺れ（ピッチベンド、±2半音が全体）
            vib_cents = ROLE_VIBRATO[part.role] * math.sin(
                2 * math.pi * vib_rate * t) * min(1.0, max(0.0, frac - 0.25) * 2)
            bend = int(8192 + (cents + vib_cents) / 200.0 * 8192)
            events.append([round(t, 4), 224, bend & 0x7F, (bend >> 7) & 0x7F])
            t += 0.02
        events.append([end, 176, 2, 0])
        events.append([end, 255, 1])                       # 舌で止める
        events.append([end + 0.02, 128, ev.midi, 0])       # 音の終わり
    events.sort(key=lambda e: e[0])
    return events


def read_mono_48k(path: Path) -> list[float]:
    with wave.open(str(path), "rb") as w:
        raw = w.readframes(w.getnframes())
    vals = [v / 32768 for v in struct.unpack(f"<{len(raw) // 2}h", raw)]
    # 48kHzから44.1kHzへ、直線で間引く（接着剤の範囲）
    out = []
    ratio = 48000 / SR
    for i in range(int(len(vals) / ratio)):
        pos = i * ratio
        lo = int(pos)
        hi = min(lo + 1, len(vals) - 1)
        out.append(vals[lo] + (vals[hi] - vals[lo]) * (pos - lo))
    return out


def replay(model_file: str, plain_id: str, events: list[list[float]],
           work: Path, tag: str) -> list[float]:
    take = work / f"{tag}.json"
    take.write_text(json.dumps(events))
    out = work / f"{tag}.wav"
    subprocess.run([str(REPLAY), str(OPENHORN / model_file), str(take),
                    str(out), "--plain", plain_id],
                   check=True, capture_output=True, text=True)
    return read_mono_48k(out)


def render_piece(piece: Piece, work: Path) -> Path:
    rng = random.Random(20261231)
    total = int((piece.beats * 60.0 / piece.tempo + 2.0) * SR)
    mix = [(0.0, 0.0)] * total
    for part_name, (model_file, plain_id) in MODELS.items():
        part = piece.parts[part_name]
        for player in range(part.players):
            events = take_events(piece, part_name, player, rng)
            if not events:
                continue
            mono = replay(model_file, plain_id, events, work,
                          f"{piece.name}-{part_name}-{player}")
            gain = part.gain * 0.42 / math.sqrt(part.players)
            pan = max(-1.0, min(1.0, part.pan + rng.gauss(0, 0.05)))
            gl = gain * math.sqrt(0.5 * (1 - pan))
            gr = gain * math.sqrt(0.5 * (1 + pan))
            for i, v in enumerate(mono[:total]):
                l, r = mix[i]
                mix[i] = (l + v * gl, r + v * gr)
        print(f"  {piece.name} {part_name} done", flush=True)
    path = OUT / f"ensemble-openhorn-{piece.name}.wav"
    write_wav_stereo(path, mix)
    return path


def render_solos(work: Path) -> None:
    """各楽器を同じ短いフレーズで鳴らす。"""
    notes = [60, 64, 67, 64, 69, 67, 64, 62, 60]
    piece = Piece("solo", tempo=120, beats=5, parts={})
    for name, (model_file, plain_id) in MODELS.items():
        events: list[list[float]] = []
        t = 0.1
        for note in notes:
            events.append([t, 144, note, 100])
            events.append([t, 255, 0])
            for i in range(11):
                events.append([t + i * 0.04, 176, 2,
                               int(20 + 85 * min(1.0, i / 3))])
            events.append([t + 0.42, 176, 2, 0])
            events.append([t + 0.45, 128, note, 0])
            t += 0.5
        mono = replay(model_file, plain_id, events, work, f"solo-{name}")
        write_wav_stereo(OUT / f"openhorn-{name}.wav",
                         [(v, v) for v in mono])


def main() -> int:
    if not REPLAY.exists():
        print("replayがありません。先に組み立ててください:")
        print("  mise exec -- cargo build --release --features single "
              "--no-default-features --bin replay "
              "--manifest-path .local/openhorn/rt/Cargo.toml")
        return 1
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        render_solos(work)
        for name in ("chorale", "pops"):
            render_piece(PIECES[name](), work)
    return 0


if __name__ == "__main__":
    sys.exit(main())
