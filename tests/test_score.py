from pathlib import Path

from pmsynth.score import identify_instrument, parse_annotation, parse_musicxml

SCORES = Path(__file__).resolve().parent.parent / "scores"


def test_chorale_parts_and_transposition():
    score = parse_musicxml(SCORES / "chorale.musicxml")
    assert score.total_beats == 32
    assert score.tempo_map == [(0.0, 72.0)]
    by_name = {part.name: part for part in score.parts}
    clarinet = by_name["Clarinet in Bb 1"]
    assert clarinet.instrument == "clarinet"
    assert clarinet.transpose_semitones == -2
    for note in clarinet.notes:
        assert note.midi_sounding == note.midi_written - 2
    horn = by_name["Horn in F"]
    assert horn.transpose_semitones == -7
    flute = by_name["Flute"]
    assert flute.notes[0].midi_sounding == 77
    assert flute.notes[7].fermata


def test_hairpin_interpolates_dynamics():
    score = parse_musicxml(SCORES / "chorale.musicxml")
    flute = score.parts[0]
    levels = [note.dynamic for note in flute.notes]
    # mf(0.58) からクレッシェンドで f(0.72) へ単調に上がる区間がある
    assert levels[8] < levels[10] < levels[12]
    assert abs(levels[12] - 0.72) < 1e-9


def test_march_full_band_and_articulations():
    score = parse_musicxml(SCORES / "march-fragment.musicxml")
    instruments = {part.instrument for part in score.parts}
    expected = {"piccolo", "flute", "oboe", "clarinet", "bass_clarinet",
                "bassoon", "alto_sax", "tenor_sax", "baritone_sax",
                "trumpet", "horn", "trombone", "euphonium", "tuba",
                "timpani", "snare_drum", "bass_drum", "cymbals",
                "glockenspiel"}
    assert expected <= instruments
    trumpet = next(p for p in score.parts if p.instrument == "trumpet")
    assert any("accent" in n.articulations for n in trumpet.notes)
    assert any(n.slur_start for n in trumpet.notes)
    assert any(n.slur_stop for n in trumpet.notes)
    # 後打ちの和音: 同じ開始拍に2音ある
    clarinet2 = next(p for p in score.parts if p.name == "Clarinet in Bb 2")
    starts = [n.start_beat for n in clarinet2.notes]
    assert len(starts) != len(set(starts))
    snare = next(p for p in score.parts if p.instrument == "snare_drum")
    assert len(snare.notes) == 64


def test_beat_to_seconds_with_tempo():
    score = parse_musicxml(SCORES / "march-fragment.musicxml")
    assert score.beat_to_seconds(2) == 1.0  # 120 BPM
    assert score.duration_seconds == 16.0


def test_identify_and_annotation():
    assert identify_instrument("Bass Clarinet") == "bass_clarinet"
    assert identify_instrument("アルトサックス") == "alto_sax"
    assert identify_instrument("Unknown Thing") is None
    assert parse_annotation("mute vib:0.8") == {"mute": True, "vib": 0.8}
    assert parse_annotation("role:melody players:1") == {
        "role": "melody", "players": 1.0}


def test_parse_midi(tmp_path):
    from pmsynth.score import parse_midi

    def vlq(value):
        out = [value & 0x7F]
        value >>= 7
        while value:
            out.append((value & 0x7F) | 0x80)
            value >>= 7
        return bytes(reversed(out))

    track = b""
    track += vlq(0) + b"\xff\x03\x07Trumpet"
    track += vlq(0) + b"\xff\x51\x03\x07\xa1\x20"  # 500000us = 120BPM
    track += vlq(0) + bytes([0xC0, 56])
    track += vlq(0) + bytes([0x90, 70, 100])
    track += vlq(480) + bytes([0x80, 70, 0])
    track += vlq(0) + bytes([0x99, 38, 90])   # スネア
    track += vlq(240) + bytes([0x89, 38, 0])
    track += vlq(0) + b"\xff\x2f\x00"
    midi = (b"MThd" + (6).to_bytes(4, "big") + (0).to_bytes(2, "big")
            + (1).to_bytes(2, "big") + (480).to_bytes(2, "big")
            + b"MTrk" + len(track).to_bytes(4, "big") + track)
    path = tmp_path / "test.mid"
    path.write_bytes(midi)
    score = parse_midi(path)
    assert score.tempo_map == [(0.0, 120.0)]
    instruments = {part.instrument for part in score.parts}
    assert instruments == {"trumpet", "snare_drum"}
    trumpet = next(p for p in score.parts if p.instrument == "trumpet")
    assert trumpet.notes[0].midi_sounding == 70
    assert trumpet.notes[0].duration_beats == 1.0
    assert trumpet.notes[0].dynamic > 0.7
