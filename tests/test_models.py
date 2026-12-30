"""各モデルの音高・安定性・パラメータ方向のテスト。"""

import numpy as np
import pytest

from pmsynth import (
    bowed_string,
    clarinet,
    fdtd_membrane,
    fdtd_plate,
    fit_modal,
    flute,
    karplus_strong,
    mass_spring_membrane,
    mass_spring_string,
    modal_resonator_bank,
    modal_synthesis,
    mode_table,
)
from pmsynth.analysis import (
    cents_error,
    decay_time_estimate,
    harmonic_amplitudes,
    peak_frequency,
    spectral_centroid,
)

SR = 44100


def assert_pitch(signal, target, cents=60, start=0.0, seconds=None):
    measured = peak_frequency(signal, SR, start=start, seconds=seconds)
    assert abs(cents_error(measured, target)) < cents, (measured, target)


def assert_stable(signal):
    assert np.all(np.isfinite(signal))
    assert np.max(np.abs(signal)) > 0.01


# --- Karplus-Strong ---

def test_karplus_pitch_and_stability():
    y = karplus_strong(220.0, duration=2.0)
    assert_stable(y)
    assert_pitch(y, 220.0, cents=30)


def test_karplus_pick_position_suppresses_even_harmonics():
    center = karplus_strong(220.0, duration=1.0, pick_position=0.5)
    off = karplus_strong(220.0, duration=1.0, pick_position=0.2)
    harm_center = harmonic_amplitudes(center, 220.0, SR, count=4, seconds=0.3)
    harm_off = harmonic_amplitudes(off, 220.0, SR, count=4, seconds=0.3)
    assert harm_center[1] < harm_off[1] * 0.5


def test_karplus_brightness_raises_centroid():
    dark = karplus_strong(220.0, duration=1.5, brightness=0.05)
    bright = karplus_strong(220.0, duration=1.5, brightness=0.95)
    assert spectral_centroid(bright, SR, start=0.05, seconds=0.5) > \
        spectral_centroid(dark, SR, start=0.05, seconds=0.5)


def test_karplus_longer_t60_decays_slower():
    short = karplus_strong(220.0, duration=3.0, t60=0.8)
    long = karplus_strong(220.0, duration=3.0, t60=4.0)
    assert decay_time_estimate(long, SR) > decay_time_estimate(short, SR)


# --- モーダル合成 ---

@pytest.mark.parametrize("model,freq", [
    ("string", 220.0), ("bar", 220.0), ("membrane", 196.0),
    ("plate", 220.0), ("tube_open", 220.0), ("tube_closed", 220.0),
])
def test_modal_pitch(model, freq):
    y = modal_synthesis(freq, duration=2.0, model=model)
    assert_stable(y)
    assert_pitch(y, freq, cents=40)


def test_modal_bell_has_hum_below_prime():
    y = modal_synthesis(220.0, duration=2.0, model="bell")
    assert_stable(y)
    # ハム（プライムの1オクターブ下）が最大ピークになる
    assert_pitch(y, 110.0, cents=40)


def test_modal_inharmonicity_stretches_partials():
    plain_freqs, _ = mode_table("string", 220.0, inharmonicity=0.0)
    stiff_freqs, _ = mode_table("string", 220.0, inharmonicity=0.001)
    assert stiff_freqs[7] / plain_freqs[7] > 1.02
    assert abs(stiff_freqs[0] - 220.0) < 1.0


def test_modal_closed_tube_odd_harmonics_only():
    y = modal_synthesis(220.0, duration=1.5, model="tube_closed")
    harm = harmonic_amplitudes(y, 220.0, SR, count=6, seconds=0.5)
    assert harm[1] < 0.05  # 2倍音がない
    assert harm[2] > 0.1   # 3倍音はある


def test_modal_resonator_bank_matches_analytic():
    excitation = np.zeros(SR)
    excitation[0] = 1.0
    bank = modal_resonator_bank(excitation, 220.0, SR, model="bar", t60=2.0)
    analytic = modal_synthesis(220.0, duration=1.0, model="bar", t60=2.0)
    assert np.max(np.abs(bank - analytic)) < 0.05 * np.max(np.abs(analytic))


# --- 導波管の持続音 ---

def test_clarinet_oscillates_at_pitch_with_odd_harmonics():
    y = clarinet(220.0, duration=2.0)
    assert_stable(y)
    assert_pitch(y, 220.0, cents=60, start=0.5, seconds=1.0)
    harm = harmonic_amplitudes(y, 220.0, SR, count=5, start=0.5, seconds=1.0)
    assert harm[1] < harm[2]  # 偶数倍音より奇数倍音が強い


def test_flute_oscillates_at_pitch():
    y = flute(440.0, duration=2.0)
    assert_stable(y)
    assert_pitch(y, 440.0, cents=80, start=0.5, seconds=1.0)


def test_bowed_string_oscillates_at_pitch():
    y = bowed_string(220.0, duration=2.0)
    assert_stable(y)
    assert_pitch(y, 220.0, cents=80, start=0.5, seconds=1.0)


def test_clarinet_breath_curve_changes_output():
    steady = clarinet(220.0, duration=2.0, breath_pressure=0.5)
    swelling = clarinet(220.0, duration=2.0,
                        breath_pressure=np.linspace(0.32, 0.62, 50))
    assert_stable(swelling)
    assert not np.allclose(steady, swelling)


# --- 質量・ばね ---

def test_mass_spring_string_pitch():
    y = mass_spring_string(220.0, duration=2.0)
    assert_stable(y)
    assert_pitch(y, 220.0, cents=60)


def test_mass_spring_membrane_stable():
    y = mass_spring_membrane(196.0, duration=2.0)
    assert_stable(y)


# --- 有限差分 ---

def test_fdtd_membrane_stable():
    y = fdtd_membrane(196.0, duration=2.0)
    assert_stable(y)


def test_fdtd_plate_stable():
    y = fdtd_plate(220.0, duration=2.0)
    assert_stable(y)


# --- 微分可能なモーダル適合 ---

def test_fit_modal_recovers_low_modes():
    freqs, gains = mode_table("bar", 220.0)
    target = modal_synthesis(220.0, duration=0.75, model="bar", t60=2.5)
    # 高いモードでも22kHzで足りるので、半分のサンプルレートで合わせる
    result = fit_modal(target[::2], freqs * 1.02, np.full(freqs.shape, 2.0),
                       gains, sample_rate=22050, steps=1500,
                       learning_rate=0.005)
    assert result["losses"][-1] < result["losses"][0] * 0.05
    # 低い4モードの周波数は1%以内に戻る
    assert np.all(np.abs(result["freqs"][:4] / freqs[:4] - 1.0) < 0.01)
