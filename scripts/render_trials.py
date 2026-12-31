#!/usr/bin/env python3
"""既製の物理モデル楽器（OSS）を、同じ短いフレーズで鳴らして聴き比べる。

音そのものはここでは作らない。Csound / ChucK / Faust / SuperCollider に
入っている出来合いの楽器を呼び、結果のWAVの音量をそろえるだけの接着剤。

フレーズ: C5 E5 G5 E5 A5 G5 E5 D5 C5（最後の音だけ長く伸ばす）
使い方: python3 scripts/render_trials.py [csound|chuck|faust|sc ...]
"""

import math
import os
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "examples" / "scale"
SR = 44100
NOTES = [72, 76, 79, 76, 81, 79, 76, 74, 72]  # MIDI番号
DURS = [0.45] * 8 + [1.4]
TARGET_PEAK = 0.89


def freq(midi: int) -> float:
    return 440.0 * 2 ** ((midi - 69) / 12)


# ---------- WAVの読み書き（音量そろえ用） ----------

def read_wav(path: Path) -> list[float]:
    """PCM16/24/32 と float32 のWAVを読み、モノラルの浮動小数点列にする。"""
    data = path.read_bytes()
    if data[:4] != b"RIFF" or data[8:12] != b"WAVE":
        raise ValueError(f"WAVではない: {path}")
    fmt = None
    samples: list[float] = []
    pos = 12
    while pos + 8 <= len(data):
        chunk_id = data[pos:pos + 4]
        size = struct.unpack_from("<I", data, pos + 4)[0]
        body = data[pos + 8:pos + 8 + size]
        if chunk_id == b"fmt ":
            audio_format, channels, _rate, _byte_rate, _align, bits = struct.unpack_from(
                "<HHIIHH", body, 0)
            fmt = (audio_format, channels, bits)
        elif chunk_id == b"data" and fmt is not None:
            audio_format, channels, bits = fmt
            if audio_format == 3 and bits == 32:
                vals = struct.unpack(f"<{len(body) // 4}f", body[:len(body) // 4 * 4])
            elif bits == 16:
                vals = [v / 32768 for v in struct.unpack(f"<{len(body) // 2}h", body)]
            elif bits == 24:
                vals = []
                for i in range(0, len(body) - 2, 3):
                    v = body[i] | body[i + 1] << 8 | body[i + 2] << 16
                    if v >= 1 << 23:
                        v -= 1 << 24
                    vals.append(v / 8388608)
            elif bits == 32:
                vals = [v / 2147483648 for v in struct.unpack(f"<{len(body) // 4}i", body)]
            else:
                raise ValueError(f"未対応のWAV形式: format={audio_format} bits={bits}")
            if channels > 1:  # 左チャンネルだけ使う（全部モノラル楽器のため）
                vals = vals[::channels]
            samples = list(vals)
        pos += 8 + size + (size % 2)
    if not samples:
        raise ValueError(f"音が入っていない: {path}")
    return samples


def write_wav(path: Path, samples: list[float]) -> None:
    """ステレオ16bit WAVとして書く（左右同じ音）。"""
    frames = b"".join(
        struct.pack("<hh", int(max(-1.0, min(1.0, s)) * 32767),
                    int(max(-1.0, min(1.0, s)) * 32767))
        for s in samples)
    header = (b"RIFF" + struct.pack("<I", 36 + len(frames)) + b"WAVEfmt "
              + struct.pack("<IHHIIHH", 16, 1, 2, SR, SR * 4, 4, 16)
              + b"data" + struct.pack("<I", len(frames)))
    path.write_bytes(header + frames)


def stats(samples: list[float]) -> tuple[float, float, float]:
    peak = max(abs(s) for s in samples)
    rms = math.sqrt(sum(s * s for s in samples) / len(samples))
    mean = sum(samples) / len(samples)
    return peak, rms, mean


def finish(name: str, samples: list[float], failures: list[str]) -> None:
    """音量をそろえて examples/ に置く。無音や直流に張り付いた音は失敗にする。"""
    peak, rms, mean = stats(samples)
    if peak < 1e-4 or rms < 1e-4:
        failures.append(f"{name}: ほぼ無音 (peak={peak:.4f} rms={rms:.4f})")
        return
    if abs(mean) > 0.3:
        failures.append(f"{name}: 音が直流に張り付いている (mean={mean:.3f})")
        return
    # 波形の偏り（直流分）は混ぜる前の下処理として取り除く
    samples = [s - mean for s in samples]
    peak, rms, _mean = stats(samples)
    scale = TARGET_PEAK / peak
    write_wav(OUT / f"{name}.wav", [s * scale for s in samples])
    print(f"  {name}.wav  peak={peak:.3f} rms={rms:.4f} "
          f"({len(samples) / SR:.1f}秒、音量をそろえて保存)")


def run(cmd: list[str], cwd: Path, timeout: int = 180,
        env: dict | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True,
                          timeout=timeout, env=env)


# ---------- Csound ----------

# 楽器名 -> 音を作る1行。p4 に音の高さ(Hz)が入る。
CSOUND_INSTRUMENTS = {
    # STK（楽器部品集）の楽器をCsound経由で使う分
    "csound-stk-clarinet": "asig STKClarinet p4, 0.8",
    "csound-stk-flute": "asig STKFlute p4, 0.8",
    "csound-stk-saxofony": "asig STKSaxofony p4, 0.5",
    "csound-stk-brass": "asig STKBrass p4, 0.8",
    "csound-stk-modalbar": "asig STKModalBar p4, 0.8",
    "csound-stk-plucked": "asig STKPlucked p4, 0.8",
    "csound-stk-stifkarp": "asig STKStifKarp p4, 0.8",
    "csound-stk-shakers": "asig STKShakers p4, 0.8",
    # Csound自身が持つ楽器
    "csound-wgclar": "asig wgclar 0.9, p4, -0.3, 0.05, 0.1, 0.2, 5.0, 0.05, 1",
    "csound-wgflute": "asig wgflute 0.9, p4, 0.45, 0.05, 0.1, 0.1, 5.0, 0.05, 1",
    "csound-wgbrass": "asig wgbrass 0.9, p4, 0.05, 5.0, 0.02, 1",
    "csound-pluck": "asig pluck 0.8, p4, p4, 1, 1",
    "csound-mandol": "asig mandol 0.8, p4, 0.5, 0.1, 0.5, 0.5, 1",
    "csound-marimba": "asig marimba 0.1, p4, 0.5, 0.5, 1, 5.0, 0.02, 1, 0.5",
    "csound-vibes": "asig vibes 0.3, p4, 0.5, 0.5, 1, 5.0, 0.02, 1, 0.5",
    "csound-gogobel": "asig gogobel 0.3, p4, 0.5, 0.5, 1, 5.0, 0.02, 1",
}


def render_csound(work: Path, failures: list[str]) -> None:
    score_lines = []
    t = 0.0
    for note, dur in zip(NOTES, DURS):
        score_lines.append(f"i1 {t:.2f} {dur:.2f} {freq(note):.2f}")
        t += dur
    score = "\n".join(score_lines)
    for name, line in CSOUND_INSTRUMENTS.items():
        csd = work / f"{name}.csd"
        csd.write_text(f"""<CsoundSynthesizer>
<CsOptions>
-o {name}-raw.wav -W
</CsOptions>
<CsInstruments>
sr = {SR}
ksmps = 32
nchnls = 1
0dbfs = 1
instr 1
  {line}
  out asig
endin
</CsInstruments>
<CsScore>
f1 0 16384 10 1
{score}
e
</CsScore>
</CsoundSynthesizer>
""")
        result = run(["csound", "-d", csd.name], work)
        raw = work / f"{name}-raw.wav"
        if result.returncode != 0 or not raw.exists():
            tail = (result.stdout + result.stderr).strip().splitlines()[-3:]
            failures.append(f"{name}: csound失敗 {' / '.join(tail)}")
            continue
        try:
            finish(name, read_wav(raw), failures)
        except ValueError as e:
            failures.append(f"{name}: {e}")


# ---------- ChucK（STK楽器入り） ----------

CHUCK_INSTRUMENTS = {
    "chuck-clarinet": ("Clarinet", 0.8, ""),
    "chuck-flute": ("Flute", 0.8, ""),
    "chuck-saxofony": ("Saxofony", 0.5, ""),
    "chuck-brass": ("Brass", 0.8, ""),
    "chuck-modalbar": ("ModalBar", 0.8, "inst.preset(0);"),
    "chuck-stifkarp": ("StifKarp", 0.8, ""),
    "chuck-mandolin": ("Mandolin", 0.5, ""),
    "chuck-shakers": ("Shakers", 0.8, "inst.preset(0);"),
}


def render_chuck(work: Path, failures: list[str]) -> None:
    notes = ", ".join(str(n) for n in NOTES)
    durs = ", ".join(str(d) for d in DURS)
    for name, (cls, vel, extra) in CHUCK_INSTRUMENTS.items():
        ck = work / f"{name}.ck"
        ck.write_text(f"""
{cls} inst => WvOut wv => blackhole;
"{name}-raw.wav" => wv.wavFilename;
wv.record(1);
{extra}
[{notes}] @=> int notes[];
[{durs}] @=> float durs[];
for (0 => int i; i < notes.cap(); i++) {{
    Std.mtof(notes[i]) => inst.freq;
    inst.noteOn({vel});
    (durs[i] * 0.92)::second => now;
    inst.noteOff({vel});
    (durs[i] * 0.08)::second => now;
}}
wv.record(0);
""")
        result = run(["chuck", "--silent", ck.name], work)
        raw = work / f"{name}-raw.wav"
        if result.returncode != 0 or not raw.exists():
            tail = (result.stdout + result.stderr).strip().splitlines()[-3:]
            failures.append(f"{name}: chuck失敗 {' / '.join(tail)}")
            continue
        try:
            finish(name, read_wav(raw), failures)
        except ValueError as e:
            failures.append(f"{name}: {e}")


# ---------- Faust（付属の出来合い楽器） ----------

FAUST_EXAMPLES = Path("/usr/share/faust/examples/physicalModeling")
FAUST_INSTRUMENTS = {
    "faust-clarinet": "clarinetMIDI.dsp",
    "faust-flute": "fluteMIDI.dsp",
    "faust-brass": "brassMIDI.dsp",
    "faust-guitar": "guitarMIDI.dsp",
    "faust-nylon-guitar": "nylonGuitarMIDI.dsp",
    "faust-electric-guitar": "elecGuitarMIDI.dsp",
    "faust-marimba": "marimbaMIDI.dsp",
    "faust-violin": "violinMIDI.dsp",
}


def render_faust(work: Path, failures: list[str]) -> None:
    if not FAUST_EXAMPLES.exists():
        failures.append("faust: 付属サンプルが見つからない "
                        f"({FAUST_EXAMPLES})")
        return
    for name, dsp_name in FAUST_INSTRUMENTS.items():
        src = FAUST_EXAMPLES / dsp_name
        if not src.exists():
            failures.append(f"{name}: {src} が無い")
            continue
        # faust2sndfile はソースの隣に実行ファイルを作るので、作業場所へ写す
        local = work / dsp_name
        shutil.copy(src, local)
        result = run(["faust2sndfile", dsp_name], work, timeout=300)
        exe = work / Path(dsp_name).stem
        if result.returncode != 0 or not exe.exists():
            tail = (result.stdout + result.stderr).strip().splitlines()[-3:]
            failures.append(f"{name}: faust2sndfile失敗 {' / '.join(tail)}")
            continue
        # 1音ずつ鳴らしてつなぐ（楽譜を直接読む機能が無いため）
        samples: list[float] = []
        ok = True
        for i, (note, dur) in enumerate(zip(NOTES, DURS)):
            note_wav = work / f"{name}-note{i}.wav"
            frames = int(dur * SR)
            result = run([str(exe), str(note_wav), "-s", str(frames),
                          "-midi-freq", f"{freq(note):.2f}",
                          "-midi-gain", "0.8", "-gate", "1"], work)
            if result.returncode != 0 or not note_wav.exists():
                tail = (result.stdout + result.stderr).strip().splitlines()[-3:]
                failures.append(f"{name}: 実行失敗 {' / '.join(tail)}")
                ok = False
                break
            try:
                note_samples = read_wav(note_wav)
            except ValueError as e:
                failures.append(f"{name}: {e}")
                ok = False
                break
            fade = min(int(0.03 * SR), len(note_samples) // 2)
            for j in range(fade):
                note_samples[j] *= j / fade
                note_samples[-1 - j] *= j / fade
            samples.extend(note_samples)
        if ok:
            finish(name, samples, failures)


# ---------- SuperCollider（部品箱。弦と太鼓の皮だけ） ----------

def render_sc(work: Path, failures: list[str]) -> None:
    total = sum(DURS) + 0.5
    events = []
    t = 0.0
    for note, dur in zip(NOTES, DURS):
        events.append(f'[{t:.2f}, [\\s_new, \\pluck, -1, 0, 0, '
                      f'\\freq, {freq(note):.2f}]]')
        events.append(f'[{t:.2f}, [\\s_new, \\membrane, -1, 0, 0, '
                      f'\\freq, {freq(note):.2f}]]')
        t += dur
    # 弦と太鼓の皮を別ファイルにするため、2回描く
    for name, synth in [("sc-pluck", "pluck"), ("sc-membrane", "membrane")]:
        ev = ",\n".join(e for e in events if f"\\{synth}," in e)
        scd = work / f"{name}.scd"
        scd.write_text(f"""
(
var defs = [
    SynthDef(\\pluck, {{ |freq = 440|
        var sig = Pluck.ar(WhiteNoise.ar(0.5), Impulse.kr(0),
            1 / freq, 1 / freq, 8, 0.5);
        Out.ar(0, sig * EnvGen.kr(Env.linen(0.001, 2.0, 0.1), doneAction: 2));
    }}),
    SynthDef(\\membrane, {{ |freq = 440|
        var exc = Impulse.ar(0) * 0.8;
        var sig = MembraneCircle.ar(exc, (freq / 440) * 0.02, 0.9999);
        Out.ar(0, sig * EnvGen.kr(Env.linen(0.001, 2.0, 0.1), doneAction: 2));
    }})
];
var score = Score([
    [0.0, [\\d_recv, defs[0].asBytes]],
    [0.0, [\\d_recv, defs[1].asBytes]],
{ev},
    [{total:.2f}, [\\c_set, 0, 0]]
]);
score.recordNRT("{work}/{name}.osc", "{work}/{name}-raw.wav",
    sampleRate: {SR}, headerFormat: "WAV", sampleFormat: "int16",
    options: ServerOptions.new.numOutputBusChannels_(1),
    action: {{ 0.exit }});
)
""")
        env = dict(os.environ, QT_QPA_PLATFORM="offscreen",
                   QTWEBENGINE_DISABLE_SANDBOX="1")
        try:
            result = run(["sclang", scd.name], work, timeout=120, env=env)
        except subprocess.TimeoutExpired:
            failures.append(f"{name}: sclangが時間内に終わらなかった")
            continue
        raw = work / f"{name}-raw.wav"
        if not raw.exists():
            tail = (result.stdout + result.stderr).strip().splitlines()[-3:]
            failures.append(f"{name}: sclang失敗 {' / '.join(tail)}")
            continue
        try:
            finish(name, read_wav(raw), failures)
        except ValueError as e:
            failures.append(f"{name}: {e}")


RENDERERS = {
    "csound": ("csound", render_csound),
    "chuck": ("chuck", render_chuck),
    "faust": ("faust2sndfile", render_faust),
    "sc": ("sclang", render_sc),
}


def check() -> int:
    """examples/ の音源が無音や直流張り付きでないか確かめる。"""
    wavs = sorted(OUT.parent.rglob("*.wav"))
    if not wavs:
        print("examples/ に音源が無い")
        return 1
    bad = 0
    for wav in wavs:
        try:
            samples = read_wav(wav)
        except ValueError as e:
            print(f"  {wav.name}: 読めない ({e})")
            bad += 1
            continue
        peak, rms, mean = stats(samples)
        ok = peak > 0.1 and rms > 0.001 and abs(mean) < 0.1
        print(f"  {wav.name}: {'OK' if ok else 'NG'} "
              f"peak={peak:.3f} rms={rms:.4f} mean={mean:.4f} "
              f"{len(samples) / SR:.1f}秒")
        bad += 0 if ok else 1
    print(f"{len(wavs)}件中 {len(wavs) - bad}件OK")
    return 1 if bad else 0


def main() -> int:
    if sys.argv[1:] == ["--check"]:
        return check()
    wanted = sys.argv[1:] or list(RENDERERS)
    unknown = [w for w in wanted if w not in RENDERERS]
    if unknown:
        print(f"知らない指定: {unknown}（{' / '.join(RENDERERS)} から選ぶ）")
        return 2
    OUT.mkdir(exist_ok=True)
    failures: list[str] = []
    with tempfile.TemporaryDirectory(prefix="oss-trials-") as tmp:
        work = Path(tmp)
        for key in wanted:
            command, renderer = RENDERERS[key]
            if shutil.which(command) is None:
                failures.append(f"{key}: {command} が入っていない（飛ばした）")
                print(f"[{key}] {command} が無いので飛ばす")
                continue
            print(f"[{key}]")
            renderer(work, failures)
    if failures:
        print("\n鳴らせなかったもの:")
        for failure in failures:
            print(f"  - {failure}")
        return 1
    print("\n全部鳴らせた")
    return 0


if __name__ == "__main__":
    sys.exit(main())
