import numpy as np

from pmsynth.analysis import peak_frequency, spectral_centroid
from pmsynth.audio import midi_to_freq
from pmsynth.instruments import INSTRUMENTS, render_guitar, render_guitar_chord
from pmsynth.score import identify_instrument

SR = 44100


def _rms(signal):
    return float(np.sqrt(np.mean(signal ** 2)))


def test_guitar_pitch_and_audible():
    for key in ("acoustic_guitar", "electric_guitar"):
        spec = INSTRUMENTS[key]
        signal = render_guitar(spec, 57, 1.5, velocity=0.7, seed=3)
        assert np.all(np.isfinite(signal))
        assert _rms(signal) > 0.02
        measured = peak_frequency(signal[SR // 4:SR], SR)
        cents = abs(1200 * np.log2(measured / midi_to_freq(57)))
        assert cents < 35


def test_guitar_mute_is_shorter_and_darker():
    spec = INSTRUMENTS["electric_guitar"]
    open_tone = render_guitar(spec, 57, 1.2, velocity=0.8, seed=3)
    muted = render_guitar(spec, 57, 1.2, velocity=0.8, seed=3, mute=True)
    tail = slice(int(0.5 * SR), int(1.0 * SR))
    assert _rms(muted[tail]) < _rms(open_tone[tail]) * 0.5
    head = slice(0, int(0.2 * SR))
    assert spectral_centroid(muted[head], SR) < spectral_centroid(
        open_tone[head], SR)


def test_electric_is_brighter_than_acoustic():
    acoustic = render_guitar(INSTRUMENTS["acoustic_guitar"], 64, 1.0,
                             velocity=0.8, seed=3)
    electric = render_guitar(INSTRUMENTS["electric_guitar"], 64, 1.0,
                             velocity=0.8, seed=3)
    segment = slice(0, int(0.4 * SR))
    assert spectral_centroid(electric[segment], SR) > spectral_centroid(
        acoustic[segment], SR)


def test_guitar_chord_strum_spreads_onset():
    spec = INSTRUMENTS["acoustic_guitar"]
    chord = [52, 59, 64, 71]
    strummed = render_guitar_chord(spec, chord, 1.0, strum_seconds=0.03,
                                   seed=3)
    together = render_guitar_chord(spec, chord, 1.0, strum_seconds=0.0,
                                   seed=3)
    assert len(strummed) > len(together)
    # ストロークは最初の打撃のピークが、同時弾きより小さい
    head = int(0.02 * SR)
    assert np.max(np.abs(strummed[:head])) < np.max(np.abs(together[:head]))


def test_guitar_identification():
    assert identify_instrument("Electric Guitar") == "electric_guitar"
    assert identify_instrument("エレキギター") == "electric_guitar"
    assert identify_instrument("Guitar") == "acoustic_guitar"
    assert identify_instrument("アコースティックギター") == "acoustic_guitar"
