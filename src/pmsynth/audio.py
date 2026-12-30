"""WAV書き出しと、音量まわりの共通部品。"""

from __future__ import annotations

import wave
from pathlib import Path

import numpy as np

SAMPLE_RATE = 44100


def normalize(signal: np.ndarray, peak: float = 0.89) -> np.ndarray:
    """ピークが peak になるよう全体を拡大縮小する。無音はそのまま返す。"""
    signal = np.asarray(signal, dtype=np.float64)
    current = np.max(np.abs(signal)) if signal.size else 0.0
    if current <= 0.0 or not np.isfinite(current):
        return signal.copy()
    return signal * (peak / current)


def fade_edges(signal: np.ndarray, sample_rate: int = SAMPLE_RATE,
               fade_ms: float = 5.0) -> np.ndarray:
    """両端に短いフェードをかけてクリックを防ぐ。"""
    out = np.array(signal, dtype=np.float64, copy=True)
    n = min(int(sample_rate * fade_ms / 1000.0), out.size // 2)
    if n > 0:
        ramp = 0.5 - 0.5 * np.cos(np.linspace(0.0, np.pi, n))
        out[:n] *= ramp
        out[-n:] *= ramp[::-1]
    return out


def write_wav(path: str | Path, signal: np.ndarray,
              sample_rate: int = SAMPLE_RATE, peak: float = 0.89) -> Path:
    """モノラル16bit PCM WAVを書く。書く前に正規化とフェードを行う。"""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    prepared = fade_edges(normalize(signal, peak=peak), sample_rate)
    if not np.all(np.isfinite(prepared)):
        raise ValueError(f"non-finite samples in signal for {path}")
    pcm = np.clip(prepared, -1.0, 1.0)
    frames = (pcm * 32767.0).astype("<i2").tobytes()
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(sample_rate)
        wav.writeframes(frames)
    return path


def read_wav(path: str | Path) -> tuple[np.ndarray, int]:
    """モノラル16bit PCM WAVを読む。テストと測定用。"""
    with wave.open(str(path), "rb") as wav:
        sample_rate = wav.getframerate()
        frames = wav.readframes(wav.getnframes())
    signal = np.frombuffer(frames, dtype="<i2").astype(np.float64) / 32768.0
    return signal, sample_rate


def concatenate_with_gaps(signals: list[np.ndarray], sample_rate: int = SAMPLE_RATE,
                          gap_seconds: float = 0.4) -> np.ndarray:
    """聴き比べ用に、無音をはさんでつなぐ。各音は個別に正規化する。"""
    gap = np.zeros(int(sample_rate * gap_seconds))
    parts: list[np.ndarray] = []
    for signal in signals:
        parts.append(fade_edges(normalize(signal), sample_rate))
        parts.append(gap)
    return np.concatenate(parts) if parts else np.zeros(0)


def midi_to_freq(midi: float) -> float:
    return 440.0 * 2.0 ** ((midi - 69.0) / 12.0)


def write_wav_stereo(path: str | Path, signal: np.ndarray,
                     sample_rate: int = SAMPLE_RATE, peak: float = 0.89) -> Path:
    """ステレオ16bit PCM WAVを書く。signalは (サンプル数, 2)。"""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    signal = np.asarray(signal, dtype=np.float64)
    if signal.ndim != 2 or signal.shape[1] != 2:
        raise ValueError("stereo signal must have shape (samples, 2)")
    if not np.all(np.isfinite(signal)):
        raise ValueError(f"non-finite samples in signal for {path}")
    current = np.max(np.abs(signal)) if signal.size else 0.0
    if current > 0:
        signal = signal * (peak / current)
    fade = min(int(sample_rate * 0.005), signal.shape[0] // 2)
    if fade > 0:
        ramp = 0.5 - 0.5 * np.cos(np.linspace(0.0, np.pi, fade))
        signal[:fade] *= ramp[:, None]
        signal[-fade:] *= ramp[::-1, None]
    pcm = np.clip(signal, -1.0, 1.0)
    frames = (pcm * 32767.0).astype("<i2").tobytes()
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(2)
        wav.setsampwidth(2)
        wav.setframerate(sample_rate)
        wav.writeframes(frames)
    return path
