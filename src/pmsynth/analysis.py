"""音高・倍音・減衰・明るさの測定。テストと測定スクリプトで共用する。"""

from __future__ import annotations

import numpy as np

from .audio import SAMPLE_RATE


def _windowed_fft(signal: np.ndarray, sample_rate: int,
                  start: float = 0.0, seconds: float | None = None):
    begin = int(start * sample_rate)
    end = signal.size if seconds is None else min(signal.size, begin + int(seconds * sample_rate))
    segment = np.asarray(signal[begin:end], dtype=np.float64)
    if segment.size < 16:
        raise ValueError("segment too short")
    window = np.hanning(segment.size)
    spectrum = np.fft.rfft(segment * window)
    freqs = np.fft.rfftfreq(segment.size, d=1.0 / sample_rate)
    return freqs, np.abs(spectrum)


def peak_frequency(signal: np.ndarray, sample_rate: int = SAMPLE_RATE,
                   start: float = 0.0, seconds: float | None = None,
                   fmin: float = 30.0, fmax: float = 8000.0) -> float:
    """最大ピークの周波数。放物線補間でビン幅より細かく読む。"""
    freqs, magnitude = _windowed_fft(signal, sample_rate, start, seconds)
    band = (freqs >= fmin) & (freqs <= fmax)
    index = int(np.argmax(np.where(band, magnitude, 0.0)))
    if 0 < index < magnitude.size - 1:
        left, center, right = magnitude[index - 1:index + 2]
        denom = left - 2.0 * center + right
        if denom != 0.0:
            shift = 0.5 * (left - right) / denom
            return float(freqs[index] + shift * (freqs[1] - freqs[0]))
    return float(freqs[index])


def harmonic_amplitudes(signal: np.ndarray, fundamental: float,
                        sample_rate: int = SAMPLE_RATE, count: int = 8,
                        start: float = 0.0, seconds: float | None = None) -> np.ndarray:
    """基本周波数の整数倍付近の最大振幅を、1倍音で割って返す。"""
    freqs, magnitude = _windowed_fft(signal, sample_rate, start, seconds)
    amps = []
    for harmonic in range(1, count + 1):
        target = fundamental * harmonic
        band = (freqs >= target * 0.94) & (freqs <= target * 1.06)
        amps.append(float(np.max(magnitude[band])) if np.any(band) else 0.0)
    amps = np.array(amps)
    return amps / amps[0] if amps[0] > 0 else amps


def spectral_centroid(signal: np.ndarray, sample_rate: int = SAMPLE_RATE,
                      start: float = 0.0, seconds: float | None = None) -> float:
    """スペクトル重心。大きいほど明るい音として使う。"""
    freqs, magnitude = _windowed_fft(signal, sample_rate, start, seconds)
    total = np.sum(magnitude)
    return float(np.sum(freqs * magnitude) / total) if total > 0 else 0.0


def rms_envelope(signal: np.ndarray, sample_rate: int = SAMPLE_RATE,
                 window_ms: float = 20.0) -> tuple[np.ndarray, np.ndarray]:
    """時刻とRMS包絡を返す。"""
    window = max(1, int(sample_rate * window_ms / 1000.0))
    count = signal.size // window
    trimmed = np.asarray(signal[:count * window], dtype=np.float64).reshape(count, window)
    rms = np.sqrt(np.mean(trimmed ** 2, axis=1))
    times = (np.arange(count) + 0.5) * window / sample_rate
    return times, rms


def decay_time_estimate(signal: np.ndarray, sample_rate: int = SAMPLE_RATE) -> float:
    """包絡がピークから-60dB落ちるまでの時間の推定。

    途中で切れている場合は、対数包絡の傾きから外挿する。
    持続音のように減衰しない場合は inf を返す。
    """
    times, rms = rms_envelope(signal, sample_rate)
    if rms.size < 4 or np.max(rms) <= 0:
        return float("inf")
    peak_index = int(np.argmax(rms))
    peak = rms[peak_index]
    below = np.where(rms[peak_index:] <= peak * 1e-3)[0]
    if below.size:
        return float(times[peak_index + below[0]] - times[peak_index])
    # -5dBから-35dBの区間で傾きを測って外挿する
    db = 20.0 * np.log10(np.maximum(rms[peak_index:], 1e-12) / peak)
    mask = (db <= -5.0) & (db >= -35.0)
    if np.sum(mask) < 3:
        return float("inf")
    slope = np.polyfit(times[peak_index:][mask], db[mask], 1)[0]
    if slope >= -1.0:
        return float("inf")
    return float(-60.0 / slope)


def cents_error(measured: float, target: float) -> float:
    return 1200.0 * np.log2(measured / target)


def measure(signal: np.ndarray, sample_rate: int = SAMPLE_RATE,
            target_freq: float | None = None) -> dict:
    """代表的な測定値を辞書で返す。"""
    result = {
        "peak": float(np.max(np.abs(signal))) if signal.size else 0.0,
        "rms": float(np.sqrt(np.mean(signal ** 2))) if signal.size else 0.0,
        "finite": bool(np.all(np.isfinite(signal))),
        "peak_freq": peak_frequency(signal, sample_rate),
        "centroid": spectral_centroid(signal, sample_rate),
        "decay_t60": decay_time_estimate(signal, sample_rate),
    }
    if target_freq is not None:
        result["target_freq"] = target_freq
        result["cents_error"] = float(cents_error(result["peak_freq"], target_freq))
    return result
