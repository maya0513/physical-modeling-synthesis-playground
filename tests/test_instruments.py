import numpy as np
import pytest

from pmsynth.instruments import (
    INSTRUMENTS,
    breath_for_dynamic,
    calibrate,
    render_percussion,
)

SUSTAINED = [s for s in INSTRUMENTS.values()
             if s.core not in ("percussion", "guitar")]
PERCUSSION = [s for s in INSTRUMENTS.values() if s.core == "percussion"]


def test_band_instruments_present():
    expected = {"piccolo", "flute", "oboe", "bassoon", "clarinet",
                "bass_clarinet", "alto_sax", "tenor_sax", "baritone_sax",
                "trumpet", "horn", "trombone", "euphonium", "tuba",
                "timpani", "snare_drum", "bass_drum", "cymbals",
                "glockenspiel", "xylophone", "marimba", "vibraphone"}
    assert expected <= set(INSTRUMENTS)


@pytest.mark.parametrize("spec", SUSTAINED, ids=[s.key for s in SUSTAINED])
def test_sustained_pitch_and_stability(spec):
    midis = [spec.midi_low + 5, (spec.midi_low + spec.midi_high) // 2,
             spec.midi_high - 5]
    rows = calibrate(spec, midis, [0.2, 0.58, 0.88], duration=0.7)
    for row in rows:
        assert row["rms"] > 0.05, row
        assert row["cents_error"] is not None
        assert abs(row["cents_error"]) < 45, row


@pytest.mark.parametrize("key", ["trumpet", "alto_sax", "trombone"])
def test_louder_is_brighter(key):
    spec = INSTRUMENTS[key]
    midi = (spec.midi_low + spec.midi_high) // 2
    rows = calibrate(spec, [midi], [0.2, 0.88], duration=0.7)
    assert rows[1]["centroid_ratio"] > rows[0]["centroid_ratio"]


@pytest.mark.parametrize("spec", PERCUSSION, ids=[s.key for s in PERCUSSION])
def test_percussion_finite_and_audible(spec):
    signal = render_percussion(spec, 60, 1.0, velocity=0.7)
    assert np.all(np.isfinite(signal))
    assert np.sqrt(np.mean(signal ** 2)) > 0.02


def test_breath_mapping_monotonic():
    for spec in SUSTAINED:
        assert breath_for_dynamic(spec, 0.1) < breath_for_dynamic(spec, 0.9)


def test_percussion_velocity_changes_brightness():
    # 強く叩くほどマレットの接触が短くなり、高い成分が増える
    spec = INSTRUMENTS["marimba"]
    ratios = []
    for velocity in (0.25, 0.9):
        signal = render_percussion(spec, 60, 0.8, velocity=velocity, seed=5)
        segment = signal[int(0.01 * 44100):int(0.25 * 44100)]
        spectrum = np.abs(np.fft.rfft(segment * np.hanning(segment.size)))
        freqs = np.fft.rfftfreq(segment.size, 1 / 44100)
        fundamental = spectrum[np.argmin(np.abs(freqs - 261.6))]
        upper = spectrum[np.argmin(np.abs(freqs - 4 * 261.6))]
        ratios.append(upper / fundamental)
    assert ratios[1] > ratios[0] * 1.5


def test_open_hi_hat_rings_longer_than_closed():
    spec = INSTRUMENTS["hi_hat"]
    closed = render_percussion(spec, 60, 1.2, velocity=0.8, seed=5,
                               open_amount=0.0)
    opened = render_percussion(spec, 60, 1.2, velocity=0.8, seed=5,
                               open_amount=1.0)
    tail = slice(int(0.4 * 44100), int(1.0 * 44100))
    assert np.sqrt(np.mean(opened[tail] ** 2)) > \
        np.sqrt(np.mean(closed[tail] ** 2)) * 3


def test_timpani_pitch_is_clear():
    from pmsynth.analysis import peak_frequency
    from pmsynth.audio import midi_to_freq

    signal = render_percussion(INSTRUMENTS["timpani"], 50, 1.5,
                               velocity=0.8, seed=5)
    measured = peak_frequency(signal[4410:44100], 44100)
    cents = abs(1200 * np.log2(measured / midi_to_freq(50)))
    assert cents < 60


def test_full_bore_instruments_have_even_harmonics():
    """円錐管・金管は偶数倍音を持ち、クラリネットは弱い。"""
    import numpy as np

    from pmsynth.audio import midi_to_freq
    from pmsynth.instruments import breath_for_dynamic, render_sustained

    def harmonic_db(key, midi, harmonic):
        spec = INSTRUMENTS[key]
        sr = 44100
        freq = midi_to_freq(midi)
        envelope = np.minimum(1.0, np.arange(sr) / (0.06 * sr))
        signal = render_sustained(
            spec, np.full(sr, freq),
            breath_for_dynamic(spec, 0.72) * envelope,
            sr, seed=7, brightness=0.72)[sr // 2:int(sr * 0.9)]
        magnitude = np.abs(np.fft.rfft(signal * np.hanning(len(signal))))
        freqs = np.fft.rfftfreq(len(signal), 1 / sr)
        amps = []
        for number in (1, harmonic):
            low = np.searchsorted(freqs, freq * number * 0.94)
            high = np.searchsorted(freqs, freq * number * 1.06)
            amps.append(magnitude[low:high].max())
        return 20 * np.log10(amps[1] / amps[0])

    clarinet = harmonic_db("clarinet", 72, 2)
    assert harmonic_db("alto_sax", 65, 2) > clarinet + 4
    assert harmonic_db("trumpet", 69, 2) > clarinet + 4
    assert harmonic_db("oboe", 74, 2) > clarinet + 4
