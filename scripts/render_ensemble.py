#!/usr/bin/env python3
"""既製楽器で吹奏楽の合奏を組み立てる接着剤。

音そのものは作らない。Csound（STKの楽器含む）とFaustのギターで鳴らす合奏と、
録音音源（SoundFont）をFluidSynthで鳴らす合奏を作る。
ここで書くのは、試験曲の音符、役割ごとの音量、人数分のばらつき、
左右の位置、ホールの響きへの送り、といった指示と混ぜ方だけ。

試験曲はどちらもオリジナル。
- chorale: 8小節のコラール風（ゆっくりした和音の移り変わり）
- pops: 8小節のポップス風断片（サックス旋律、後打ち、合いの手）

使い方: python3 scripts/render_ensemble.py [csound|musescore ...]
"""

import math
import random
import shutil
import struct
import subprocess
import sys
import tempfile
import wave
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "examples" / "scale"
SR = 44100
TARGET_PEAK = 0.89


def freq(midi: float) -> float:
    return 440.0 * 2 ** ((midi - 69) / 12)


@dataclass
class Part:
    name: str
    instrument: str          # Csoundで使う既製楽器の種類
    players: int
    role: str                # melody / harmony / bass / rhythm / hit
    gain: float
    pan: float               # -1 左 .. 1 右
    gm_program: int          # 録音音源用の楽器番号
    cutoff: float = 6000.0   # 金管の明るさの目安（Hz）
    reverb: float = 0.25     # ホールの響きへの送り量


@dataclass
class Event:
    start: float   # 拍
    dur: float     # 拍
    midi: int
    part: str
    velocity: float = 0.8


@dataclass
class Piece:
    name: str
    tempo: float             # 1分あたりの拍数
    beats: float
    parts: dict[str, Part]
    events: list[Event] = field(default_factory=list)

    def add(self, part: str, start: float, dur: float, midi: int,
            velocity: float = 0.8) -> None:
        self.events.append(Event(start, dur, midi, part, velocity))


def wind_parts() -> dict[str, Part]:
    """吹奏楽の編成。Csoundに無い楽器は代用でまかなう。"""
    parts = [
        # 名前, Csoundの楽器, 人数, 役割, 音量, 左右, 録音音源の楽器番号
        Part("flute", "flute", 4, "melody", 1.00, -0.25, 73),
        Part("oboe", "clarinet", 2, "melody", 0.55, -0.10, 68),      # 代用
        Part("clarinet", "clarinet", 6, "harmony", 0.80, -0.35, 71),
        Part("bass-clarinet", "sax", 2, "bass", 0.55, -0.20, 71),
        Part("alto-sax", "sax", 3, "harmony", 0.75, 0.15, 65),
        Part("tenor-sax", "sax", 2, "harmony", 0.65, 0.30, 66),
        Part("trumpet", "brass", 4, "hit", 0.95, 0.25, 56, cutoff=5200),
        Part("horn", "brass", 3, "harmony", 0.70, -0.45, 60, cutoff=2600),
        Part("trombone", "brass", 3, "harmony", 0.80, 0.45, 57, cutoff=3600),
        Part("euphonium", "brass", 2, "harmony", 0.70, 0.10, 57, cutoff=3000),
        Part("tuba", "brass", 2, "bass", 0.95, 0.0, 58, cutoff=1800),
        Part("marimba", "marimba", 1, "rhythm", 0.65, 0.35, 12),
        Part("vibraphone", "vibes", 1, "harmony", 0.45, -0.35, 11),
        Part("guitar", "guitar", 1, "rhythm", 0.80, 0.40, 27),
        Part("percussion", "percussion", 1, "rhythm", 0.90, 0.0, 0),
    ]
    return {p.name: p for p in parts}


# 和音: (低音, 和音の音の並び)。試験曲はオリジナル。
CHORALE_CHORDS = [  # ハ長調、1小節に1和音、8小節
    (48, [60, 64, 67]), (53, [57, 60, 65]), (48, [60, 64, 67]),
    (55, [59, 62, 67]), (57, [60, 64, 69]), (53, [57, 60, 65]),
    (55, [59, 62, 67]), (48, [60, 64, 67]),
]
CHORALE_MELODY = [72, 69, 72, 71, 72, 69, 71, 72]  # 小節ごとの旋律の頭


def make_chorale() -> Piece:
    piece = Piece("chorale", tempo=72, beats=32, parts=wind_parts())
    for bar, ((bass, chord), melody) in enumerate(
            zip(CHORALE_CHORDS, CHORALE_MELODY)):
        t = bar * 4.0
        swell = 0.75 + 0.25 * math.sin(math.pi * (bar + 0.5) / 8)
        # 旋律は2分音符2つ
        piece.add("flute", t, 2, melody, swell)
        piece.add("flute", t + 2, 2, chord[2] + 5, swell * 0.95)
        piece.add("oboe", t, 4, melody - 12, swell * 0.9)
        # 和音の内声は全音符
        for part, note in [("clarinet", chord[0]), ("alto-sax", chord[1]),
                           ("tenor-sax", chord[2] - 12),
                           ("horn", chord[0] - 5), ("trombone", chord[1] - 12),
                           ("euphonium", chord[2] - 5),
                           ("vibraphone", chord[1] + 12)]:
            piece.add(part, t, 4, note, swell * 0.8)
        piece.add("trumpet", t, 4, melody - 12, swell * 0.85)
        # 低音
        piece.add("tuba", t, 4, bass, swell)
        piece.add("bass-clarinet", t, 4, bass + 7, swell * 0.8)
        # マリンバは小節の頭だけ
        piece.add("marimba", t, 1, chord[0] + 12, 0.6)
    return piece


POPS_CHORDS = [  # ヘ長調、F C Dm Bb を2回
    (41, [53, 57, 60]), (48, [55, 60, 64]), (50, [57, 62, 65]),
    (46, [58, 62, 65]),
] * 2
# サックス旋律（小節内の拍, 長さ, 音）
POPS_MELODY = [
    [(0.0, 1.0, 69), (1.5, 0.5, 72), (2.0, 1.5, 74), (3.5, 0.5, 72)],
    [(0.0, 1.0, 76), (1.0, 1.0, 74), (2.5, 1.5, 72)],
    [(0.0, 1.0, 74), (1.5, 0.5, 77), (2.0, 1.0, 76), (3.0, 1.0, 74)],
    [(0.0, 2.0, 70), (2.0, 1.0, 69), (3.0, 1.0, 67)],
    [(0.0, 1.0, 69), (1.5, 0.5, 72), (2.0, 1.5, 77), (3.5, 0.5, 76)],
    [(0.0, 1.0, 76), (1.0, 1.0, 79), (2.5, 1.5, 76)],
    [(0.0, 1.0, 74), (1.5, 0.5, 72), (2.0, 1.0, 74), (3.0, 1.0, 70)],
    [(0.0, 3.0, 69), (3.0, 1.0, 65)],
]


def make_pops() -> Piece:
    piece = Piece("pops", tempo=112, beats=32, parts=wind_parts())
    # サックスを旋律に
    piece.parts["alto-sax"].role = "melody"
    piece.parts["alto-sax"].gain = 1.15
    piece.parts["alto-sax"].players = 1
    for bar, ((bass, chord), melody) in enumerate(
            zip(POPS_CHORDS, POPS_MELODY)):
        t = bar * 4.0
        for off, dur, note in melody:
            piece.add("alto-sax", t + off, dur, note, 0.95)
            piece.add("flute", t + off, dur, note + 12, 0.55)
        # 後打ち（2拍目と4拍目）の管楽器
        for beat in (1.0, 3.0):
            for part, note in [("clarinet", chord[0] + 12),
                               ("tenor-sax", chord[1]),
                               ("horn", chord[0]), ("trombone", chord[1] - 12)]:
                piece.add(part, t + beat, 0.45, note, 0.8)
        # トランペットの合いの手（小節の終わり）
        if bar % 2 == 1:
            piece.add("trumpet", t + 3.5, 0.5, chord[2] + 12, 0.9)
            piece.add("trumpet", t + 3.5, 0.5, chord[1] + 12, 0.85)
        # 低音は8分音符で歩く
        for i in range(8):
            note = bass + (7 if i % 4 == 2 else 12 if i % 4 == 3 else 0)
            piece.add("tuba", t + i * 0.5, 0.45, note, 0.9)
            piece.add("bass-clarinet", t + i * 0.5, 0.45, note + 12, 0.6)
        # ギターは裏拍カッティング（和音を短く）
        for beat in (0.5, 1.5, 2.5, 3.5):
            for note in chord:
                piece.add("guitar", t + beat, 0.3, note + 12, 0.75)
        # マリンバは和音の分散
        for i in range(8):
            piece.add("marimba", t + i * 0.5, 0.4,
                      chord[i % 3] + 24, 0.5)
        # 打楽器: 36=バスドラム代わり 38=スネア代わり 42=ハイハット代わり
        for beat in (0.0, 2.0):
            piece.add("percussion", t + beat, 0.4, 36, 1.0)
        for beat in (1.0, 3.0):
            piece.add("percussion", t + beat, 0.3, 38, 0.9)
        for i in range(8):
            piece.add("percussion", t + i * 0.5, 0.15, 42, 0.55)
    return piece


PIECES = {"chorale": make_chorale, "pops": make_pops}


# ---------- WAVの読み書きと混ぜ合わせ（接着剤） ----------

def read_wav_stereo(path: Path) -> list[tuple[float, float]]:
    with wave.open(str(path), "rb") as w:
        channels, width, frames = w.getnchannels(), w.getsampwidth(), w.getnframes()
        raw = w.readframes(frames)
    if width == 2:
        vals = [v / 32768 for v in struct.unpack(f"<{len(raw) // 2}h", raw)]
    elif width == 4:
        vals = [v / 2147483648 for v in struct.unpack(f"<{len(raw) // 4}i", raw)]
    else:
        raise ValueError(f"未対応のWAV形式: {path} width={width}")
    if channels == 1:
        return [(v, v) for v in vals]
    return list(zip(vals[0::channels], vals[1::channels]))


def write_wav_stereo(path: Path, samples: list[tuple[float, float]]) -> None:
    peak = max((max(abs(l), abs(r)) for l, r in samples), default=0.0)
    rms0 = math.sqrt(sum(l * l + r * r for l, r in samples)
                     / (2 * len(samples))) if samples else 0.0
    # 聴き比べ用に、平均の大きさ（RMS）で音量をそろえる。
    # ただし一番大きい所が上限を超えない範囲で。
    scale = min(TARGET_PEAK / peak, 0.12 / rms0) if peak > 0 and rms0 > 0 else 1.0
    frames = b"".join(
        struct.pack("<hh",
                    int(max(-1.0, min(1.0, l * scale)) * 32767),
                    int(max(-1.0, min(1.0, r * scale)) * 32767))
        for l, r in samples)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(frames)
    rms = math.sqrt(sum(l * l + r * r for l, r in samples) / (2 * len(samples)))
    print(f"  {path.name} peak={peak:.3f} rms={rms:.4f} {len(samples) / SR:.1f}秒")


def mix_into(base: list[tuple[float, float]],
             add: list[tuple[float, float]], gain: float,
             start_sec: float = 0.0) -> list[tuple[float, float]]:
    offset = int(start_sec * SR)
    need = offset + len(add)
    if need > len(base):
        base = base + [(0.0, 0.0)] * (need - len(base))
    out = list(base)
    for i, (l, r) in enumerate(add):
        bl, br = out[offset + i]
        out[offset + i] = (bl + l * gain, br + r * gain)
    return out


# ---------- Csound中心の合奏 ----------

CSOUND_HEADER = """
sr = 44100
ksmps = 32
nchnls = 2
0dbfs = 1

; p4=周波数 p5=音量 p6=左右(-1..1) p7=響きへの送り p8=ビブラートの深さ
; p9=明るさの上限(Hz)

instr 1 ; クラリネット（オーボエの代用も）
  kvib lfo p8, 5.2
  kenv linsegr 0, 0.04, 1, 0.01, 1, 0.05, 0
  asig STKClarinet p4, 0.8
  asig tone asig, p9
  aout = asig * kenv * p5
  outs aout * sqrt(0.5 * (1 - p6)), aout * sqrt(0.5 * (1 + p6))
  chnmix aout * p7, "revL"
  chnmix aout * p7, "revR"
endin

instr 2 ; フルート
  kvib lfo p8 * 1.6, 5.6
  kenv linsegr 0, 0.04, 1, 0.01, 1, 0.05, 0
  asig STKFlute p4, 0.8
  aout = asig * kenv * p5
  outs aout * sqrt(0.5 * (1 - p6)), aout * sqrt(0.5 * (1 + p6))
  chnmix aout * p7, "revL"
  chnmix aout * p7, "revR"
endin

instr 3 ; サックス風
  kvib lfo p8, 5.0
  kenv linsegr 0, 0.04, 1, 0.01, 1, 0.05, 0
  asig STKSaxofony p4, 0.5
  asig tone asig, p9
  aout = asig * kenv * p5
  outs aout * sqrt(0.5 * (1 - p6)), aout * sqrt(0.5 * (1 + p6))
  chnmix aout * p7, "revL"
  chnmix aout * p7, "revR"
endin

instr 4 ; 金管一般（明るさの上限で楽器の区別を付ける）
  kvib lfo p8 * 0.6, 5.0
  kenv linsegr 0, 0.04, 1, 0.01, 1, 0.05, 0
  asig STKBrass p4, 0.8
  asig tone asig, p9
  aout = asig * kenv * p5
  outs aout * sqrt(0.5 * (1 - p6)), aout * sqrt(0.5 * (1 + p6))
  chnmix aout * p7, "revL"
  chnmix aout * p7, "revR"
endin

instr 5 ; マリンバ
  asig marimba 0.1, p4, 0.5, 0.5, 1, 5.0, 0.02, 1, 0.5
  aout = asig * p5 * 2.0
  outs aout * sqrt(0.5 * (1 - p6)), aout * sqrt(0.5 * (1 + p6))
  chnmix aout * p7, "revL"
  chnmix aout * p7, "revR"
endin

instr 6 ; ヴィブラフォン
  asig vibes 0.3, p4, 0.5, 0.5, 1, 5.0, 0.02, 1, 0.5
  aout = asig * p5 * 2.0
  outs aout * sqrt(0.5 * (1 - p6)), aout * sqrt(0.5 * (1 + p6))
  chnmix aout * p7, "revL"
  chnmix aout * p7, "revR"
endin

instr 7 ; 板状打楽器（ティンパニの代用）
  asig STKModalBar p4, 0.8
  kenv linsegr 0, 0.005, 1, p3, 1, 0.1, 0
  aout = asig * kenv * p5
  outs aout * sqrt(0.5 * (1 - p6)), aout * sqrt(0.5 * (1 + p6))
  chnmix aout * p7, "revL"
  chnmix aout * p7, "revR"
endin

instr 8 ; 振る打楽器（ハイハット・スネアの代用）
  asig STKShakers p4, 0.8
  kenv linsegr 0, 0.003, 1, p3, 1, 0.05, 0
  aout = asig * kenv * p5
  outs aout * sqrt(0.5 * (1 - p6)), aout * sqrt(0.5 * (1 + p6))
  chnmix aout * p7, "revL"
  chnmix aout * p7, "revR"
endin

instr 99 ; ホールの響き
  aL chnget "revL"
  aR chnget "revR"
  aoutL, aoutR reverbsc aL, aR, 0.82, 9000
  outs aoutL * 0.4, aoutR * 0.4
  chnclear "revL", "revR"
endin
"""

INSTRUMENT_NUMBER = {"clarinet": 1, "flute": 2, "sax": 3, "brass": 4,
                     "marimba": 5, "vibes": 6}
ROLE_VIBRATO = {"melody": 0.004, "harmony": 0.002, "bass": 0.0,
                "rhythm": 0.0, "hit": 0.001}
ROLE_JITTER_MS = {"melody": 4.0, "harmony": 7.0, "bass": 3.0,
                  "rhythm": 2.5, "hit": 3.0}


def csound_score(piece: Piece) -> str:
    sec_per_beat = 60.0 / piece.tempo
    rng = random.Random(20261231)
    lines = ["f1 0 16384 10 1", f"i99 0 {piece.beats * sec_per_beat + 3:.2f}"]
    for ev in piece.events:
        part = piece.parts[ev.part]
        if part.instrument == "guitar":
            continue  # Faustのギターを後で混ぜる
        for player in range(part.players):
            jitter = rng.gauss(0, ROLE_JITTER_MS[part.role]) / 1000.0
            cents = rng.gauss(0, 4.0) if part.players > 1 else 0.0
            start = max(0.0, ev.start * sec_per_beat + jitter)
            dur = ev.dur * sec_per_beat + 0.08
            amp = (part.gain * ev.velocity * 0.34
                   / math.sqrt(part.players))
            pan = max(-1.0, min(1.0, part.pan + rng.gauss(0, 0.05)))
            if part.instrument == "percussion":
                # 36=低い板 38=振る音(強) 42=振る音(弱)
                if ev.midi == 36:
                    number, f, a = 7, freq(38), amp * 1.1
                elif ev.midi == 38:
                    number, f, a = 8, 3200.0, amp * 0.9
                else:
                    number, f, a = 8, 6500.0, amp * 0.55
                lines.append(
                    f"i{number} {start:.3f} {dur:.3f} {f:.1f} {a:.3f} "
                    f"{pan:.2f} {part.reverb:.2f} 0 {part.cutoff:.0f}")
                continue
            number = INSTRUMENT_NUMBER[part.instrument]
            f = freq(ev.midi + cents / 100.0)
            vib = ROLE_VIBRATO[part.role] if ev.dur >= 1.5 else 0.0
            lines.append(
                f"i{number} {start:.3f} {dur:.3f} {f:.2f} {amp:.3f} "
                f"{pan:.2f} {part.reverb:.2f} {vib:.4f} {part.cutoff:.0f}")
    return "\n".join(lines)


def render_faust_guitar(piece: Piece, work: Path) -> list[tuple[float, float]]:
    """Faust付属のギターを音ごとに鳴らして、曲の長さに並べる。"""
    src = Path("/usr/share/faust/examples/physicalModeling/guitarMIDI.dsp")
    if not src.exists() or shutil.which("faust2sndfile") is None:
        print("  Faustギターが無いのでギターは無し")
        return []
    shutil.copy(src, work / "guitarMIDI.dsp")
    result = subprocess.run(["faust2sndfile", "guitarMIDI.dsp"], cwd=work,
                            capture_output=True, text=True, timeout=300)
    exe = work / "guitarMIDI"
    if result.returncode != 0 or not exe.exists():
        print("  Faustギターの準備に失敗したのでギターは無し")
        return []
    sec_per_beat = 60.0 / piece.tempo
    total = int((piece.beats * sec_per_beat + 1.0) * SR)
    track = [(0.0, 0.0)] * total
    part = piece.parts["guitar"]
    for i, ev in enumerate(e for e in piece.events if e.part == "guitar"):
        note_wav = work / f"guitar-note{i}.wav"
        frames = int((ev.dur * sec_per_beat + 0.25) * SR)
        result = subprocess.run(
            [str(exe), str(note_wav), "-s", str(frames),
             "-midi-freq", f"{freq(ev.midi):.2f}",
             "-midi-gain", f"{0.55 * ev.velocity:.2f}", "-gate", "1"],
            cwd=work, capture_output=True, text=True, timeout=60)
        if result.returncode != 0 or not note_wav.exists():
            continue
        samples = read_wav_stereo(note_wav)
        # 短く切ってカッティングらしくする
        keep = int((ev.dur * sec_per_beat + 0.06) * SR)
        samples = samples[:keep]
        fade = min(int(0.02 * SR), len(samples))
        samples = [(l * (1 - j / fade) if j < fade else l,
                    r * (1 - j / fade) if j < fade else r)
                   for j, (l, r) in enumerate(reversed(samples))]
        samples.reverse()
        left = math.sqrt(0.5 * (1 - part.pan))
        right = math.sqrt(0.5 * (1 + part.pan))
        samples = [(l * left, r * right) for l, r in samples]
        track = mix_into(track, samples, part.gain,
                         ev.start * sec_per_beat)
    return track


def render_csound_ensemble(piece: Piece, work: Path) -> Path:
    csd = work / f"csound-{piece.name}.csd"
    csd.write_text(f"""<CsoundSynthesizer>
<CsOptions>
-o csound-{piece.name}-raw.wav -W
</CsOptions>
<CsInstruments>
{CSOUND_HEADER}
</CsInstruments>
<CsScore>
{csound_score(piece)}
e
</CsScore>
</CsoundSynthesizer>
""")
    result = subprocess.run(["csound", "-d", csd.name], cwd=work,
                            capture_output=True, text=True, timeout=600)
    raw = work / f"csound-{piece.name}-raw.wav"
    if result.returncode != 0 or not raw.exists():
        tail = (result.stdout + result.stderr).strip().splitlines()[-5:]
        raise RuntimeError(f"Csound {piece.name}: csound失敗 {' / '.join(tail)}")
    samples = read_wav_stereo(raw)
    guitar = render_faust_guitar(piece, work)
    if guitar:
        samples = mix_into(samples, guitar, 0.8)
    out = OUT / f"ensemble-csound-{piece.name}.wav"
    write_wav_stereo(out, samples)
    return out


# ---------- 録音音源の合奏（MIDIファイルを作ってFluidSynthで鳴らす） ----------

def vlq(value: int) -> bytes:
    out = [value & 0x7F]
    value >>= 7
    while value:
        out.append(0x80 | (value & 0x7F))
        value >>= 7
    return bytes(reversed(out))


def write_midi(piece: Piece, path: Path) -> None:
    """パートごとにチャンネルを割り当てたMIDIファイルを作る。"""
    ticks = 480
    part_names = [n for n in piece.parts
                  if any(e.part == n for e in piece.events)]
    channels = {}
    next_ch = 0
    for name in part_names:
        if name == "percussion":
            channels[name] = 9
        else:
            if next_ch == 9:
                next_ch += 1
            channels[name] = next_ch
            next_ch += 1
    tracks = []
    # テンポのトラック
    tempo_us = int(60_000_000 / piece.tempo)
    meta = (b"\x00\xff\x51\x03" + tempo_us.to_bytes(3, "big")
            + b"\x00\xff\x2f\x00")
    tracks.append(meta)
    for name in part_names:
        part = piece.parts[name]
        ch = channels[name]
        events: list[tuple[int, bytes]] = []
        if name != "percussion":
            events.append((0, bytes([0xC0 | ch, part.gm_program])))
        volume = int(max(1, min(127, 100 * part.gain)))
        pan = int(max(0, min(127, 64 + part.pan * 40)))
        events.append((0, bytes([0xB0 | ch, 7, volume])))
        events.append((0, bytes([0xB0 | ch, 10, pan])))
        events.append((0, bytes([0xB0 | ch, 91, 70])))  # 響きの送り
        for ev in piece.events:
            if ev.part != name:
                continue
            start = int(ev.start * ticks)
            end = int((ev.start + ev.dur) * ticks)
            vel = int(max(1, min(127, 105 * ev.velocity)))
            events.append((start, bytes([0x90 | ch, ev.midi, vel])))
            events.append((end, bytes([0x80 | ch, ev.midi, 0])))
        events.sort(key=lambda e: (e[0], e[1][0] & 0xF0))
        data = b""
        last = 0
        for tick, msg in events:
            data += vlq(tick - last) + msg
            last = tick
        data += b"\x00\xff\x2f\x00"
        tracks.append(data)
    header = b"MThd" + struct.pack(">IHHH", 6, 1, len(tracks), ticks)
    body = b"".join(b"MTrk" + struct.pack(">I", len(t)) + t for t in tracks)
    path.write_bytes(header + body)


SOUNDFONTS = [
    "/usr/share/sounds/sf3/MuseScore_General.sf3",
    "/usr/share/sounds/sf2/FluidR3_GM.sf2",
]


def render_musescore_ensemble(piece: Piece, work: Path) -> Path:
    soundfont = next((s for s in SOUNDFONTS if Path(s).exists()), None)
    if soundfont is None:
        raise RuntimeError("録音音源（SoundFont）が見つからない")
    print(f"  録音音源: {soundfont}")
    midi = work / f"musescore-{piece.name}.mid"
    write_midi(piece, midi)
    raw = work / f"musescore-{piece.name}-raw.wav"
    result = subprocess.run(
        ["fluidsynth", "-ni", "-F", str(raw), "-r", str(SR),
         "-o", "synth.reverb.active=1", "-o", "synth.chorus.active=1",
         soundfont, str(midi)],
        capture_output=True, text=True, timeout=600)
    if result.returncode != 0 or not raw.exists():
        tail = (result.stdout + result.stderr).strip().splitlines()[-5:]
        raise RuntimeError(f"MuseScore General {piece.name}: fluidsynth失敗 {' / '.join(tail)}")
    samples = read_wav_stereo(raw)
    # 響きの尾を少し残して切り、音量をそろえる
    out = OUT / f"ensemble-musescore-{piece.name}.wav"
    write_wav_stereo(out, samples)
    return out


def main() -> int:
    wanted = sys.argv[1:] or ["csound", "musescore"]
    OUT.mkdir(exist_ok=True)
    failures = []
    with tempfile.TemporaryDirectory(prefix="ensemble-") as tmp:
        work = Path(tmp)
        for piece_name, make in PIECES.items():
            piece = make()
            if "csound" in wanted:
                print(f"[Csound {piece_name}]")
                try:
                    render_csound_ensemble(piece, work)
                except Exception as e:  # noqa: BLE001
                    failures.append(str(e))
                    print(f"  失敗: {e}")
            if "musescore" in wanted:
                print(f"[MuseScore General {piece_name}]")
                try:
                    render_musescore_ensemble(piece, work)
                except Exception as e:  # noqa: BLE001
                    failures.append(str(e))
                    print(f"  失敗: {e}")
    if failures:
        print("\n失敗したもの:")
        for f in failures:
            print(f"  - {f}")
        return 1
    print("\n全部鳴らせた")
    return 0


if __name__ == "__main__":
    sys.exit(main())
