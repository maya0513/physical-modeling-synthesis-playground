"""外部OSS（Faust / ChucK / Csound）の例を描画して examples/ に置く。

必要な道具が入っていない場合は、その分を飛ばして理由を表示する。
Faustは sndfile アーキテクチャでコンパイルするため、libsndfile の
開発用ヘッダ（Debian/Ubuntuでは libsndfile1-dev）が要る。
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
from scipy.io import wavfile

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from pmsynth import write_wav  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
EXAMPLES = ROOT / "examples"
LOCAL = ROOT / ".local" / "external-render"


def save_mono(source: Path, name: str) -> None:
    rate, data = wavfile.read(source)
    if data.ndim > 1:
        data = data.mean(axis=1)
    if data.dtype == np.int16:
        signal = data.astype(np.float64) / 32768.0
    elif data.dtype == np.int32:
        signal = data.astype(np.float64) / 2147483648.0
    else:
        signal = data.astype(np.float64)
    write_wav(EXAMPLES / name, signal, sample_rate=rate)
    print(f"wrote examples/{name}")


def render_faust() -> None:
    if not shutil.which("faust") or not shutil.which("g++"):
        print("skip faust: faust or g++ not found")
        return
    architecture = Path("/usr/share/faust/sndfile.cpp")
    if not architecture.exists():
        print("skip faust: sndfile architecture not found")
        return
    jobs = [
        ("karplus.dsp", ["-gate", "1"], "external-faust-karplus.wav"),
        ("clarinet.dsp", ["-gate", "1"], "external-faust-clarinet.wav"),
        ("modal-bell.dsp", ["-bell-gate", "1"], "external-faust-modal-bell.wav"),
    ]
    for dsp, args, out_name in jobs:
        cpp = LOCAL / (dsp + ".cpp")
        program = LOCAL / dsp.replace(".dsp", "")
        result = subprocess.run(
            ["faust", "-a", str(architecture), "-o", str(cpp),
             str(ROOT / "external" / "faust" / dsp)],
            capture_output=True, text=True)
        if result.returncode != 0:
            print(f"skip faust {dsp}: {result.stderr.strip()[:200]}")
            continue
        result = subprocess.run(
            ["g++", "-O2", "-DFILE_MODE", str(cpp), "-o", str(program),
             "-lsndfile"],
            capture_output=True, text=True)
        if result.returncode != 0:
            print(f"skip faust {dsp}: compile failed "
                  f"({result.stderr.strip()[:200]})")
            continue
        raw = LOCAL / out_name
        result = subprocess.run([str(program), *args, str(raw)],
                                capture_output=True, text=True)
        if result.returncode != 0 or not raw.exists():
            print(f"skip faust {dsp}: render failed "
                  f"({result.stderr.strip()[:200]})")
            continue
        save_mono(raw, out_name)


def render_chuck() -> None:
    if not shutil.which("chuck"):
        print("skip chuck: chuck not found")
        return
    for ck in ["clarinet.ck", "flute.ck", "bowed.ck"]:
        out_name = f"external-chuck-{ck.replace('.ck', '')}.wav"
        raw = LOCAL / out_name
        recorder = LOCAL / "record.ck"
        recorder.write_text(
            'dac => WvOut w => blackhole;\n'
            f'"{raw}" => w.wavFilename;\n'
            '12::second => now;\n'
            'w.closeFile();\n',
            encoding="utf-8")
        result = subprocess.run(
            ["chuck", "--silent", "--srate:44100",
             str(ROOT / "external" / "chuck" / ck), str(recorder)],
            capture_output=True, text=True, timeout=60)
        if result.returncode != 0 or not raw.exists():
            print(f"skip chuck {ck}: {result.stderr.strip()[:200]}")
            continue
        # 録音側は12秒回るので、末尾の無音を切る
        rate, data = wavfile.read(raw)
        mono = data.mean(axis=1) if data.ndim > 1 else data
        nonzero = np.where(np.abs(mono) > 10)[0]
        end = min(len(mono), (nonzero[-1] + rate // 2) if nonzero.size else len(mono))
        trimmed = LOCAL / ("trimmed-" + out_name)
        wavfile.write(trimmed, rate, data[:end])
        save_mono(trimmed, out_name)


def render_csound() -> None:
    if not shutil.which("csound"):
        print("skip csound: csound not found")
        return
    for csd, raw_name in [("wgclar.csd", "wgclar.wav"),
                          ("wgflute.csd", "wgflute.wav"),
                          ("pluck.csd", "pluck.wav")]:
        result = subprocess.run(
            ["csound", str(ROOT / "external" / "csound" / csd)],
            cwd=LOCAL, capture_output=True, text=True, timeout=120)
        raw = LOCAL / raw_name
        if result.returncode != 0 or not raw.exists():
            print(f"skip csound {csd}: {result.stderr.strip()[:200]}")
            continue
        save_mono(raw, f"external-csound-{csd.replace('.csd', '')}.wav")


def main() -> None:
    LOCAL.mkdir(parents=True, exist_ok=True)
    render_faust()
    render_chuck()
    render_csound()


if __name__ == "__main__":
    main()
