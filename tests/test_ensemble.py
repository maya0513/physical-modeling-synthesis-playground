from pathlib import Path

import numpy as np

from pmsynth.ensemble import (
    EnsembleOptions,
    _bus_saturate,
    _player_profiles,
    part_role,
    render_score,
)
from pmsynth.instruments import INSTRUMENTS
from pmsynth.performance import PerformedNote, perform_part, render_performed_note
from pmsynth.score import Part, parse_musicxml

SCORES = Path(__file__).resolve().parent.parent / "scores"


def test_perform_part_dynamics_and_slur():
    score = parse_musicxml(SCORES / "march-fragment.musicxml")
    trumpet = next(p for p in score.parts if p.instrument == "trumpet")
    performed = perform_part(score, trumpet)
    assert performed[0].dynamic < performed[-1].dynamic  # クレシェンド
    assert any(n.slur_to_next for n in performed)
    assert any(n.slur_from_previous for n in performed)
    assert any("accent" in n.articulations for n in performed)


def test_intonation_offsets_applied():
    score = parse_musicxml(SCORES / "chorale.musicxml")
    offsets = []
    for part in score.parts:
        offsets.extend(n.cents_offset for n in perform_part(score, part))
    assert min(offsets) < -8.0  # 長三度を低く寄せる


def test_staccato_shorter_than_tenuto():
    spec = INSTRUMENTS["trumpet"]
    base = dict(instrument="trumpet", midi=70, start_seconds=0.0,
                duration_seconds=0.5, dynamic=0.72, dynamic_end=0.72)
    staccato = render_performed_note(
        spec, PerformedNote(**base, articulations=frozenset({"staccato"})), seed=3)
    tenuto = render_performed_note(
        spec, PerformedNote(**base, articulations=frozenset({"tenuto"})), seed=3)
    sr = 44100
    tail = slice(int(0.35 * sr), int(0.5 * sr))
    assert np.sqrt(np.mean(staccato[tail] ** 2)) < np.sqrt(np.mean(tenuto[tail] ** 2))


def test_mute_is_quieter_and_darker():
    from pmsynth.analysis import spectral_centroid

    spec = INSTRUMENTS["trumpet"]
    base = dict(instrument="trumpet", midi=70, start_seconds=0.0,
                duration_seconds=0.8, dynamic=0.72, dynamic_end=0.72)
    open_tone = render_performed_note(spec, PerformedNote(**base), seed=3)
    muted = render_performed_note(
        spec, PerformedNote(**base, annotations={"mute": True}), seed=3)
    segment = slice(22050, 33075)
    assert np.sqrt(np.mean(muted[segment] ** 2)) < np.sqrt(np.mean(open_tone[segment] ** 2))
    assert spectral_centroid(muted[segment], 44100) < spectral_centroid(
        open_tone[segment], 44100)


def test_render_chorale_small():
    score = parse_musicxml(SCORES / "chorale.musicxml")
    mix, info = render_score(score, EnsembleOptions(players_scale=0, seed=1))
    assert mix.ndim == 2 and mix.shape[1] == 2
    assert np.all(np.isfinite(mix))
    assert info.players_total == len(score.parts)
    assert info.voices > 0
    assert np.sqrt(np.mean(mix ** 2)) > 0.01
    assert info.warnings == []


def test_unison_players_add_voices():
    score = parse_musicxml(SCORES / "chorale.musicxml")
    _, single = render_score(score, EnsembleOptions(players_scale=0, seed=1))
    _, full = render_score(score, EnsembleOptions(players_scale=1.0, seed=1))
    assert full.players_total > single.players_total
    assert full.voices > single.voices * 2


def test_part_role_annotation_and_inference():
    from pmsynth.score import Annotation

    annotated = Part(part_id="P1", name="Flute", instrument="flute",
                     annotations=[Annotation("P1", 0, "role:melody")])
    assert part_role(annotated) == "melody"
    assert part_role(Part("P2", "Tuba", "tuba")) == "bass"
    assert part_role(Part("P3", "Snare Drum", "snare_drum")) == "rhythm"
    assert part_role(Part("P4", "Horn", "horn")) == "harmony"


def test_role_balance_brings_melody_forward():
    # 同じ音を吹く旋律と持続和音では、旋律の寄与が大きくなる
    score = parse_musicxml(SCORES / "chorale.musicxml")
    _, info = render_score(score, EnsembleOptions(
        players_scale=0, seed=1, collect_stems=True))
    rms = {name: float(np.sqrt(np.mean(stem ** 2)))
           for name, stem in info.stems.items()}
    assert info.part_roles["Flute"] == "melody"
    assert rms["Flute"] > rms["Clarinet in Bb 2"] * 2
    assert info.reverb_ratio < 0.3


def test_player_profiles_are_consistent_and_varied():
    rng = np.random.default_rng(0)
    profiles = _player_profiles(rng, 8, EnsembleOptions(), timing_sd=0.004)
    assert len(profiles) == 8
    # 奏者ごとに癖が違う（全員同じではない）
    assert len({round(p.detune_cents, 3) for p in profiles}) > 4
    assert len({round(p.vibrato_rate_scale, 3) for p in profiles}) > 4


def test_onset_compensation_larger_for_low_instruments():
    assert INSTRUMENTS["tuba"].onset_seconds > INSTRUMENTS["flute"].onset_seconds
    assert INSTRUMENTS["trombone"].onset_seconds >= INSTRUMENTS["trumpet"].onset_seconds


def test_bus_saturation_reduces_crest():
    signal = np.array([0.1, -0.2, 3.0, -3.0, 0.15])
    saturated = _bus_saturate(signal, 1.15)
    assert np.max(np.abs(saturated)) < np.max(np.abs(signal))
    # 小さい信号はほぼそのまま
    assert abs(saturated[0] - 0.1) < 0.01


def test_pops_fragment_roles_and_guitar():
    score = parse_musicxml(SCORES / "pops-fragment.musicxml")
    roles = {part.name: part_role(part) for part in score.parts}
    assert roles["Alto Saxophone Solo"] == "melody"
    assert roles["Electric Guitar"] == "rhythm"
    assert roles["Tuba"] == "bass"
    assert roles["Trumpet in Bb"] == "hit"
    assert roles["Horn in F"] == "harmony"
    guitar = next(p for p in score.parts if p.name == "Electric Guitar")
    assert guitar.instrument == "electric_guitar"
    # カッティングの和音がある（同じ開始拍に複数音）
    starts = [n.start_beat for n in guitar.notes]
    assert len(starts) != len(set(starts))


def test_phrase_arch_shapes_melody_dynamics():
    score = parse_musicxml(SCORES / "pops-fragment.musicxml")
    sax = next(p for p in score.parts if p.name == "Alto Saxophone Solo")
    performed = perform_part(score, sax, role="melody")
    assert performed
    assert all(0.0 <= n.phrase_position <= 1.0 for n in performed)
    # 楽譜の強弱が同じでも、フレーズの形で強弱に差が付く
    assert max(n.dynamic for n in performed) > min(
        n.dynamic for n in performed)


def test_slurred_phrase_has_no_silent_gap():
    from pmsynth.performance import render_performed_phrase

    spec = INSTRUMENTS["clarinet"]
    notes = [
        PerformedNote(instrument="clarinet", midi=72, start_seconds=0.0,
                      duration_seconds=0.5, dynamic=0.65, dynamic_end=0.65,
                      slur_to_next=True),
        PerformedNote(instrument="clarinet", midi=76, start_seconds=0.5,
                      duration_seconds=0.5, dynamic=0.65, dynamic_end=0.65,
                      slur_from_previous=True),
    ]
    signal = render_performed_phrase(spec, notes, seed=3)
    around = signal[int(0.46 * 44100):int(0.54 * 44100)]
    assert np.sqrt(np.mean(around ** 2)) > 0.03
