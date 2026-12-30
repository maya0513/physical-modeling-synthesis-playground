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
