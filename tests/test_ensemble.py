from pathlib import Path

import numpy as np

from pmsynth.ensemble import EnsembleOptions, render_score
from pmsynth.instruments import INSTRUMENTS
from pmsynth.performance import PerformedNote, perform_part, render_performed_note
from pmsynth.score import parse_musicxml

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
    assert -14.0 in offsets  # 長三度の寄せ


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
