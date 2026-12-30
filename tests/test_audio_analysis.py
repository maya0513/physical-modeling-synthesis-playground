"""共通部品（WAV・測定）のテスト。"""

import numpy as np
import pytest

from pmsynth.analysis import decay_time_estimate, peak_frequency
from pmsynth.audio import normalize, read_wav, write_wav

SR = 44100


def test_normalize_peak():
    y = normalize(np.array([0.1, -0.2, 0.05]), peak=0.89)
    assert np.max(np.abs(y)) == pytest.approx(0.89)


def test_wav_round_trip(tmp_path):
    t = np.arange(SR) / SR
    y = 0.5 * np.sin(2.0 * np.pi * 330.0 * t)
    path = write_wav(tmp_path / "tone.wav", y, SR)
    loaded, rate = read_wav(path)
    assert rate == SR
    assert loaded.size == SR
    assert abs(peak_frequency(loaded, SR) - 330.0) < 2.0
    assert np.max(np.abs(loaded)) <= 0.9


def test_decay_estimate_on_exponential():
    t = np.arange(3 * SR) / SR
    y = np.exp(-np.log(1000.0) * t / 2.0) * np.sin(2.0 * np.pi * 220.0 * t)
    estimate = decay_time_estimate(y, SR)
    assert 1.6 < estimate < 2.5
