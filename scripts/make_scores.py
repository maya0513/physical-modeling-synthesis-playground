"""試験曲のMusicXMLを生成する。

コラール（変ロ長調、8小節）、オリジナルのマーチ風断片（8小節）、
オリジナルのポップス風断片（12小節）。
いずれもこのスクリプトで作ったもので、既存曲の編曲ではない。
各パートの役割（role:melody 等）も注記として楽譜に書く。
音高は実音で書き、移調楽器の書かれた音高への変換はここで行う。
"""

from __future__ import annotations

from pathlib import Path
from xml.sax.saxutils import escape

DIVISIONS = 4  # 四分音符 = 4
# フラット優先の音名表（吹奏楽の調に寄せる）
SPELLING = [("C", 0), ("D", -1), ("D", 0), ("E", -1), ("E", 0), ("F", 0),
            ("G", -1), ("G", 0), ("A", -1), ("A", 0), ("B", -1), ("B", 0)]


def pitch_xml(midi: int, unpitched: bool = False) -> str:
    step, alter = SPELLING[midi % 12]
    octave = midi // 12 - 1
    if unpitched:
        return (f"<unpitched><display-step>{step}</display-step>"
                f"<display-octave>{octave}</display-octave></unpitched>")
    alter_xml = f"<alter>{alter}</alter>" if alter else ""
    return f"<pitch><step>{step}</step>{alter_xml}<octave>{octave}</octave></pitch>"


def note_xml(midi: int | None, beats: float, transpose: int, *,
             articulations: tuple[str, ...] = (), slur: str | None = None,
             tie: str | None = None, fermata: bool = False,
             chord: bool = False, unpitched: bool = False) -> str:
    duration = int(round(beats * DIVISIONS))
    parts = ["<note>"]
    if chord:
        parts.append("<chord/>")
    if midi is None:
        parts.append("<rest/>")
    else:
        parts.append(pitch_xml(midi - transpose, unpitched=unpitched))
    parts.append(f"<duration>{duration}</duration><voice>1</voice>")
    if tie:
        parts.append(f'<tie type="{tie}"/>')
    notations = []
    if articulations:
        notations.append("<articulations>" + "".join(
            f"<{a}/>" for a in articulations) + "</articulations>")
    if slur:
        notations.append(f'<slur type="{slur}" number="1"/>')
    if fermata:
        notations.append("<fermata/>")
    if tie:
        notations.append(f'<tied type="{tie}"/>')
    if notations:
        parts.append("<notations>" + "".join(notations) + "</notations>")
    parts.append("</note>")
    return "".join(parts)


def direction_xml(kind: str, value: str) -> str:
    if kind == "dynamic":
        return (f"<direction><direction-type><dynamics><{value}/></dynamics>"
                f"</direction-type></direction>")
    if kind == "wedge":
        return (f'<direction><direction-type><wedge type="{value}"/>'
                f"</direction-type></direction>")
    if kind == "words":
        return (f"<direction><direction-type><words>{escape(value)}</words>"
                f"</direction-type></direction>")
    if kind == "tempo":
        return (f"<direction><direction-type><metronome>"
                f"<beat-unit>quarter</beat-unit><per-minute>{value}</per-minute>"
                f"</metronome></direction-type>"
                f'<sound tempo="{value}"/></direction>')
    raise ValueError(kind)


class PartSpec:
    def __init__(self, name: str, transpose: int = 0, unpitched: bool = False,
                 role: str | None = None, players: int | None = None):
        self.name = name
        self.transpose = transpose
        self.unpitched = unpitched
        # (開始拍, 種別, 値) の方向指示
        self.directions: list[tuple[float, str, str]] = []
        # 役割（旋律・低音・リズム等）と奏者数は注記として楽譜に書く
        annotation = []
        if role:
            annotation.append(f"role:{role}")
        if players:
            annotation.append(f"players:{players}")
        if annotation:
            self.directions.append((0, "words", " ".join(annotation)))
        # (開始拍, 実音midi列 or None, 拍数, オプション)
        self.notes: list[tuple[float, list[int] | None, float, dict]] = []

    def add(self, start: float, midi, beats: float, **options) -> None:
        midis = None if midi is None else (midi if isinstance(midi, list) else [midi])
        self.notes.append((start, midis, beats, options))

    def sequence(self, start: float, items: list, **options) -> float:
        """[(midi, 拍数), ...] を順に置く。midiがNoneなら休符。"""
        position = start
        for midi, beats in items:
            self.add(position, midi, beats, **options)
            position += beats
        return position


def score_xml(title: str, parts: list[PartSpec], bars: int,
              beats_per_bar: float = 4.0) -> str:
    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<score-partwise version="4.0">',
           f"<work><work-title>{escape(title)}</work-title></work>",
           "<part-list>"]
    for index, part in enumerate(parts, start=1):
        out.append(
            f'<score-part id="P{index}"><part-name>{escape(part.name)}</part-name>'
            f"<score-instrument><instrument-name>{escape(part.name)}</instrument-name>"
            f"</score-instrument></score-part>")
    out.append("</part-list>")
    for index, part in enumerate(parts, start=1):
        out.append(f'<part id="P{index}">')
        for bar in range(bars):
            bar_start = bar * beats_per_bar
            bar_end = bar_start + beats_per_bar
            out.append(f'<measure number="{bar + 1}">')
            if bar == 0:
                transpose_xml = ""
                if part.transpose:
                    transpose_xml = ("<transpose><diatonic>0</diatonic>"
                                     f"<chromatic>{part.transpose}</chromatic></transpose>")
                out.append(f"<attributes><divisions>{DIVISIONS}</divisions>"
                           f"{transpose_xml}</attributes>")
            events: list[tuple[float, int, str]] = []
            for beat, kind, value in part.directions:
                if bar_start <= beat < bar_end:
                    events.append((beat, 0, direction_xml(kind, value)))
            for start, midis, beats, options in part.notes:
                if not (bar_start <= start < bar_end):
                    continue
                if midis is None:
                    events.append((start, 1, note_xml(None, beats, part.transpose)))
                else:
                    for chord_index, midi in enumerate(midis):
                        events.append((start, 1 + chord_index, note_xml(
                            midi, beats, part.transpose,
                            articulations=options.get("articulations", ()),
                            slur=options.get("slur") if chord_index == 0 else None,
                            tie=options.get("tie") if chord_index == 0 else None,
                            fermata=options.get("fermata", False) and chord_index == 0,
                            chord=chord_index > 0,
                            unpitched=part.unpitched)))
            for _, _, xml in sorted(events):
                out.append(xml)
            out.append("</measure>")
        out.append("</part>")
    out.append("</score-partwise>")
    return "\n".join(out) + "\n"


def nearest_chord_tone(chord: list[int], center: int) -> int:
    candidates = [tone + 12 * k for tone in chord for k in range(-2, 3)]
    return min(candidates, key=lambda value: abs(value - center))


# コードは (ルートの実音midi, コードトーンのピッチクラス列)
BB, EB, F, GM, C7 = 46, 51, 53, 55, 48
CHORDS = {
    "Bb": (46, [10, 2, 5]), "Eb": (51, [3, 7, 10]), "F": (53, [5, 9, 0]),
    "Gm": (55, [7, 10, 2]), "C7": (48, [0, 4, 7, 10]),
}


def chorale() -> str:
    """変ロ長調のコラール。半音符で和音が移る。"""
    progression = ["Bb", "Eb", "Bb", "F", "Gm", "Eb", "Bb", "F",
                   "Bb", "Eb", "Gm", "C7", "Eb", "F", "Bb", "Bb"]
    melody = [77, 74, 75, 74, 74, 75, 74, 72,
              77, 75, 74, 72, 75, 72, 70, 70]
    parts = []
    flute = PartSpec("Flute", role="melody")
    flute.directions += [(0, "tempo", "72"), (0, "dynamic", "mf"),
                        (16, "wedge", "crescendo"), (24, "dynamic", "f"),
                        (24, "wedge", "stop"), (28, "wedge", "diminuendo"),
                        (32, "wedge", "stop")]
    for index, midi in enumerate(melody):
        flute.add(index * 2, midi, 2, fermata=index in (7, 15))
    parts.append(flute)

    oboe = PartSpec("Oboe", role="counter")
    oboe.directions += [(0, "dynamic", "mp")]
    for index, midi in enumerate(melody):
        oboe.add(index * 2, midi - 12, 2)
    parts.append(oboe)

    def harmony(name: str, transpose: int, center: int, dynamic: str,
                root_only: bool = False, role: str = "harmony") -> PartSpec:
        part = PartSpec(name, transpose, role=role)
        part.directions += [(0, "dynamic", dynamic)]
        previous = center
        for index, chord_name in enumerate(progression):
            root, tones = CHORDS[chord_name]
            if root_only:
                midi = root
            else:
                # 声部進行: 前の音に近く、同音の連続には少し罰則を付ける
                candidates = [tone + 12 * k for tone in tones for k in range(3, 7)
                              if abs(tone + 12 * k - center) <= 8]
                midi = min(candidates,
                           key=lambda value: abs(value - previous)
                           + (2.5 if value == previous and index else 0.0))
                previous = midi
            part.add(index * 2, midi, 2)
        return part

    parts.append(harmony("Clarinet in Bb 1", -2, 70, "mf"))
    parts.append(harmony("Clarinet in Bb 2", -2, 65, "mp"))
    parts.append(harmony("Alto Saxophone", -9, 65, "mp"))
    parts.append(harmony("Trumpet in Bb", -2, 70, "mf"))
    parts.append(harmony("Horn in F", -7, 62, "mp"))
    parts.append(harmony("Trombone", 0, 58, "mf"))
    parts.append(harmony("Euphonium", 0, 58, "mf", role="counter"))
    tuba = harmony("Tuba", 0, 46, "mf", root_only=True, role="bass")
    parts.append(tuba)
    return score_xml("コラール（試験用）", parts, bars=8)


def march() -> str:
    """オリジナルのマーチ風断片。全編成の試験用。"""
    bar_chords = ["Bb", "Eb", "Bb", "F", "Bb", "Eb", "F", "Bb"]
    melody = [
        [70, 74, 77, 74], [75, 74, 72, 70], [69, 72, 77, 75], [74, 74, 72, 72],
        [70, 74, 77, 79], [77, 75, 74, 72], [74, 70, 69, 72], [70, None, None, None],
    ]
    parts = []

    def melody_part(name: str, transpose: int, octave: int, dynamic: str,
                    tempo: bool = False, role: str = "melody") -> PartSpec:
        part = PartSpec(name, transpose, role=role)
        part.directions += [(0, "dynamic", dynamic)]
        if tempo:
            part.directions.insert(0, (0, "tempo", "120"))
        if name.startswith("Trumpet"):
            part.directions += [(16, "wedge", "crescendo"), (24, "dynamic", "ff"),
                                (24, "wedge", "stop")]
        for bar, notes in enumerate(melody):
            for beat, midi in enumerate(notes):
                if midi is None:
                    if beat == 1:
                        part.add(bar * 4 + 1, None, 3)
                    continue
                options = {}
                if bar == 7:
                    options = {"articulations": ("tenuto",)}
                    part.add(bar * 4, midi + octave, 4, **options)
                    break
                if beat == 0:
                    options["articulations"] = ("accent",)
                elif bar in (0, 1, 2):
                    options["articulations"] = ("staccato",)
                if bar == 4 and beat == 0:
                    options["slur"] = "start"
                if bar == 5 and beat == 3:
                    options["slur"] = "stop"
                part.add(bar * 4 + beat, midi + octave, 1, **options)
        return part

    parts.append(melody_part("Piccolo", 12, 12, "mf", role="counter"))
    parts.append(melody_part("Flute", 0, 12, "mf", tempo=True))
    parts.append(melody_part("Oboe", 0, 0, "mp", role="counter"))
    parts.append(melody_part("Clarinet in Bb 1", -2, 0, "mf"))
    parts.append(melody_part("Trumpet in Bb 1", -2, 0, "f"))
    parts.append(melody_part("Glockenspiel", 24, 12, "mf", role="counter"))

    def accompaniment(name: str, transpose: int, center: int, dynamic: str) -> PartSpec:
        """2拍目と4拍目に和音を置く後打ち。"""
        part = PartSpec(name, transpose, role="rhythm")
        part.directions += [(0, "dynamic", dynamic)]
        for bar, chord_name in enumerate(bar_chords):
            _, tones = CHORDS[chord_name]
            chord = sorted({nearest_chord_tone([t + 60 for t in tones], center + offset)
                            for offset in (-4, 3)})
            for beat in (1, 3):
                if bar == 7 and beat == 3:
                    continue
                part.add(bar * 4 + beat, chord, 0.5, articulations=("staccato",))
                part.add(bar * 4 + beat + 0.5, None, 0.5)
            part.add(bar * 4, None, 1)
            part.add(bar * 4 + 2, None, 1)
        return part

    parts.append(accompaniment("Clarinet in Bb 2", -2, 65, "mp"))
    parts.append(accompaniment("Alto Saxophone", -9, 63, "mp"))
    parts.append(accompaniment("Horn in F", -7, 60, "mp"))
    parts.append(accompaniment("Trombone", 0, 56, "mf"))

    def bass_line(name: str, transpose: int, octave: int, dynamic: str) -> PartSpec:
        part = PartSpec(name, transpose, role="bass")
        part.directions += [(0, "dynamic", dynamic)]
        for bar, chord_name in enumerate(bar_chords):
            root, _ = CHORDS[chord_name]
            part.add(bar * 4, root + octave, 1, articulations=("accent",))
            part.add(bar * 4 + 1, None, 1)
            part.add(bar * 4 + 2, root + 7 + octave, 1)
            part.add(bar * 4 + 3, None, 1)
        return part

    parts.append(bass_line("Bassoon", 0, 0, "mp"))
    parts.append(bass_line("Bass Clarinet", -14, 0, "mp"))
    parts.append(bass_line("Tenor Saxophone", -14, 0, "mp"))
    parts.append(bass_line("Baritone Saxophone", -21, -12, "mf"))
    parts.append(bass_line("Euphonium", 0, 12, "mf"))
    parts.append(bass_line("Tuba", 0, -12, "f"))

    timpani = PartSpec("Timpani", role="bass")
    timpani.directions += [(0, "dynamic", "mf")]
    for bar, chord_name in enumerate(bar_chords):
        root, _ = CHORDS[chord_name]
        timpani.add(bar * 4, root + 12, 1, articulations=("accent",))
        timpani.add(bar * 4 + 1, None, 1)
        timpani.add(bar * 4 + 2, root + 19, 1)
        timpani.add(bar * 4 + 3, None, 1)
    parts.append(timpani)

    snare = PartSpec("Snare Drum", unpitched=True, role="rhythm")
    snare.directions += [(0, "dynamic", "mf")]
    for bar in range(8):
        for eighth in range(8):
            accent = eighth in (2, 6)
            snare.add(bar * 4 + eighth * 0.5, 72, 0.5,
                      articulations=("accent",) if accent else ())
    parts.append(snare)

    bass_drum = PartSpec("Bass Drum", unpitched=True, role="rhythm")
    bass_drum.directions += [(0, "dynamic", "f")]
    for bar in range(8):
        bass_drum.add(bar * 4, 60, 1, articulations=("accent",))
        bass_drum.add(bar * 4 + 1, None, 1)
        bass_drum.add(bar * 4 + 2, 60, 1)
        bass_drum.add(bar * 4 + 3, None, 1)
    parts.append(bass_drum)

    cymbals = PartSpec("Cymbals", unpitched=True, role="hit")
    cymbals.directions += [(0, "dynamic", "f")]
    cymbals.add(0, 84, 4, articulations=("accent",))
    cymbals.add(16, 84, 4, articulations=("accent",))
    for bar in (1, 2, 3, 5, 6, 7):
        cymbals.add(bar * 4, None, 4)
    parts.append(cymbals)
    return score_xml("マーチ風断片（試験用）", parts, bars=8)


# ポップス断片のコード: (ルート実音, コードトーンのピッチクラス)
POPS_CHORDS = {
    "Eb": (39, [3, 7, 10, 2]), "Cm": (36, [0, 3, 7, 10]),
    "Ab": (44, [8, 0, 3, 7]), "Bb": (46, [10, 2, 5, 8]),
    "Fm": (41, [5, 8, 0, 3]),
}


def pops() -> str:
    """オリジナルのポップス／フュージョン寄り断片（12小節、変ホ長調）。

    役割分担が聴こえる編曲の試験用。サックス旋律が前に出て、
    低音とドラムが土台を作り、後打ちと合いの手の管楽器が入る。
    既存曲の旋律・編曲の再現ではない。
    """
    bars_chords = ["Eb", "Bb", "Ab", "Bb", "Eb", "Cm",
                   "Ab", "Bb", "Fm", "Bb", "Eb", "Eb"]
    parts = []

    def tones_near(chord_name: str, center: int, count: int = 2) -> list[int]:
        _, tones = POPS_CHORDS[chord_name]
        candidates = sorted({tone + 12 * k for tone in tones
                             for k in range(3, 8)})
        chosen = sorted(candidates, key=lambda v: abs(v - center))[:count]
        return sorted(chosen)

    # 旋律: アルトサックスのソロ（1人）。2小節のイントロ後に登場する。
    sax = PartSpec("Alto Saxophone Solo", -9, role="melody", players=1)
    sax.directions += [(0, "tempo", "132"), (0, "dynamic", "f")]
    melody = {
        2: [(None, 0.5), (75, 0.5), (79, 1), (77, 0.5), (75, 0.5), (72, 1)],
        3: [(74, 1.5), (70, 0.5), (74, 0.5), (77, 1.5)],
        4: [(79, 1), (77, 0.5), (75, 0.5), (74, 0.5), (72, 0.5), (70, 1)],
        5: [(72, 2), (75, 0.5), (74, 0.5), (72, 1)],
        6: [(None, 0.5), (72, 0.5), (75, 1), (79, 0.5), (82, 0.5), (79, 1)],
        7: [(77, 1.5), (74, 0.5), (70, 0.5), (74, 1.5)],
        8: [(77, 1), (75, 0.5), (72, 0.5), (74, 0.5), (75, 0.5), (77, 1)],
        9: [(74, 2), (70, 1), (None, 1)],
        10: [(75, 1), (79, 1), (82, 2)],
        11: [(79, 3), (None, 1)],
    }
    sax.add(0, None, 8)
    for bar, items in melody.items():
        position = bar * 4
        for index, (midi, beats) in enumerate(items):
            options = {}
            if midi is not None and index == 0:
                options["articulations"] = ("accent",)
            if bar in (2, 6) and index == 1:
                options["slur"] = "start"
            if bar in (5, 9) and index == len(items) - 1:
                options["slur"] = "stop"
            sax.add(position, midi, beats, **options)
            position += beats
    sax.directions += [(44, "words", "fall")]
    parts.append(sax)

    # 対旋律: フルートとクラリネット1の長い音（旋律の後ろで支える）
    for name, transpose, center in (("Flute", 0, 79),
                                    ("Clarinet in Bb 1", -2, 70)):
        part = PartSpec(name, transpose, role="counter")
        part.directions += [(0, "dynamic", "mf")]
        part.add(0, None, 8)
        for bar in range(2, 12):
            chord = tones_near(bars_chords[bar], center, count=1)[0]
            part.add(bar * 4, chord, 4)
        parts.append(part)

    # 持続和音: クラリネット2とホルンの内声（小さく下げる）
    for name, transpose, center in (("Clarinet in Bb 2", -2, 63),
                                    ("Horn in F", -7, 60)):
        part = PartSpec(name, transpose, role="harmony")
        part.directions += [(0, "dynamic", "mp")]
        for bar, chord_name in enumerate(bars_chords):
            part.add(bar * 4, tones_near(chord_name, center), 2)
            part.add(bar * 4 + 2, tones_near(chord_name, center + 2), 2)
        parts.append(part)

    # 後打ち: アルト2、テナー、トロンボーンの短い和音（2拍目と4拍目）
    for name, transpose, center in (("Alto Saxophone 2", -9, 63),
                                    ("Tenor Saxophone", -14, 56),
                                    ("Trombone", 0, 60)):
        part = PartSpec(name, transpose, role="rhythm")
        part.directions += [(0, "dynamic", "mf")]
        for bar, chord_name in enumerate(bars_chords):
            if bar == 11:
                part.add(bar * 4, tones_near(chord_name, center), 1,
                         articulations=("accent",))
                part.add(bar * 4 + 1, None, 3)
                continue
            part.add(bar * 4, None, 1)
            for beat in (1, 3):
                part.add(bar * 4 + beat, tones_near(chord_name, center), 0.5,
                         articulations=("staccato", "accent"))
                part.add(bar * 4 + beat + 0.5, None, 0.5)
            part.add(bar * 4 + 2, None, 1)
        parts.append(part)

    # 合いの手: トランペットの短いスタブ（イントロとフレーズの切れ目）
    trumpet = PartSpec("Trumpet in Bb", -2, role="hit")
    trumpet.directions += [(0, "dynamic", "f")]
    hit_bars = {0: [0, 1.5, 3], 1: [0, 2.5], 5: [3, 3.5], 9: [3, 3.5],
                11: [0]}
    for bar in range(12):
        hits = hit_bars.get(bar, [])
        position = bar * 4
        for hit in hits:
            if hit > position - bar * 4:
                trumpet.add(position, None, bar * 4 + hit - position)
            trumpet.add(bar * 4 + hit,
                        tones_near(bars_chords[bar], 74), 0.5,
                        articulations=("staccato", "accent"))
            position = bar * 4 + hit + 0.5
        if position < bar * 4 + 4:
            trumpet.add(position, None, bar * 4 + 4 - position)
    parts.append(trumpet)

    # 低音: チューバ、バリトンサックス、バスクラリネットの同じライン
    for name, transpose, octave in (("Tuba", 0, 0),
                                    ("Baritone Saxophone", -21, 12),
                                    ("Bass Clarinet", -14, 12)):
        part = PartSpec(name, transpose, role="bass")
        part.directions += [(0, "dynamic", "mf")]
        for bar, chord_name in enumerate(bars_chords):
            root, _ = POPS_CHORDS[chord_name]
            root += octave
            if bar == 11:
                part.add(bar * 4, root, 2, articulations=("accent",))
                part.add(bar * 4 + 2, None, 2)
                continue
            pattern = [(root, 0.75), (None, 0.25), (root, 0.5),
                       (root + 7, 0.5), (root, 1), (root + 12, 0.5),
                       (root + 10, 0.5)]
            position = bar * 4
            for midi, beats in pattern:
                options = {}
                if midi is not None and beats <= 0.5:
                    options["articulations"] = ("staccato",)
                part.add(position, midi, beats, **options)
                position += beats
        parts.append(part)

    # リズムギター: 裏拍のコード・カッティングと、表拍のミュート音。
    # 土台の一部として、ドラムと低音の間を埋める。
    guitar = PartSpec("Electric Guitar", 0, role="rhythm", players=1)
    guitar.directions += [(0, "dynamic", "mf")]
    for bar, chord_name in enumerate(bars_chords):
        if bar == 11:
            guitar.add(bar * 4, tones_near(chord_name, 62, count=4), 2,
                       articulations=("accent",))
            guitar.add(bar * 4 + 2, None, 2)
            continue
        root, _ = POPS_CHORDS[chord_name]
        for eighth in range(8):
            start = bar * 4 + eighth * 0.5
            if eighth % 2 == 0:
                guitar.add(start, root + 12, 0.5,
                           articulations=("staccato",))
            else:
                guitar.add(start, tones_near(chord_name, 62, count=3), 0.5,
                           articulations=("staccato", "accent"))
    parts.append(guitar)

    # ヴィブラフォンのコンピング（コードトーンの分散）
    vib = PartSpec("Vibraphone", 0, role="rhythm")
    vib.directions += [(0, "dynamic", "mp")]
    for bar, chord_name in enumerate(bars_chords):
        _, tones = POPS_CHORDS[chord_name]
        chord = [nearest_chord_tone([t + 60 for t in tones], 68 + offset)
                 for offset in (-7, 0, 5, 9)]
        for eighth in range(8):
            vib.add(bar * 4 + eighth * 0.5, chord[eighth % len(chord)], 0.5)
    parts.append(vib)

    # ドラム: スネアのバックビート、バスドラム、ハイハット、シンバル
    snare = PartSpec("Snare Drum", unpitched=True, role="rhythm")
    snare.directions += [(0, "dynamic", "f")]
    for bar in range(12):
        if bar == 9:  # フィルイン
            for sixteenth in range(16):
                snare.add(bar * 4 + sixteenth * 0.25, 72, 0.25,
                          articulations=("accent",) if sixteenth % 4 == 0
                          else ())
            continue
        if bar == 11:
            snare.add(bar * 4, 72, 1, articulations=("accent",))
            snare.add(bar * 4 + 1, None, 3)
            continue
        snare.add(bar * 4, None, 1)
        snare.add(bar * 4 + 1, 72, 1, articulations=("accent",))
        snare.add(bar * 4 + 2, None, 1)
        snare.add(bar * 4 + 3, 72, 1, articulations=("accent",))
    parts.append(snare)

    bass_drum = PartSpec("Bass Drum", unpitched=True, role="rhythm")
    bass_drum.directions += [(0, "dynamic", "f")]
    for bar in range(12):
        if bar == 11:
            bass_drum.add(bar * 4, 60, 2, articulations=("accent",))
            bass_drum.add(bar * 4 + 2, None, 2)
            continue
        for start, beats in ((0, 1), (1, 0.75), (1.75, 0.75), (2.5, 1.5)):
            bass_drum.add(bar * 4 + start, 60, beats,
                          articulations=("accent",) if start == 0 else ())
    parts.append(bass_drum)

    hi_hat = PartSpec("Hi-Hat", unpitched=True, role="rhythm")
    hi_hat.directions += [(0, "dynamic", "mf")]
    for bar in range(12):
        if bar == 11:
            hi_hat.add(bar * 4, 84, 1, articulations=("accent",))
            hi_hat.add(bar * 4 + 1, None, 3)
            continue
        for eighth in range(8):
            hi_hat.add(bar * 4 + eighth * 0.5, 84, 0.5,
                       articulations=("accent",) if eighth % 2 else ())
    parts.append(hi_hat)

    cymbals = PartSpec("Cymbals", unpitched=True, role="hit")
    cymbals.directions += [(0, "dynamic", "f")]
    for bar in range(12):
        if bar in (0, 2, 6, 10, 11):
            cymbals.add(bar * 4, 84, 4, articulations=("accent",))
        else:
            cymbals.add(bar * 4, None, 4)
    parts.append(cymbals)

    timpani = PartSpec("Timpani", role="bass")
    timpani.directions += [(0, "dynamic", "mf")]
    for bar in range(12):
        if bar in (0, 6, 10, 11):
            root, _ = POPS_CHORDS[bars_chords[bar]]
            timpani.add(bar * 4, root + 12, 2, articulations=("accent",))
            timpani.add(bar * 4 + 2, None, 2)
        else:
            timpani.add(bar * 4, None, 4)
    parts.append(timpani)
    return score_xml("ポップス風断片（試験用）", parts, bars=12)


def main() -> None:
    scores_dir = Path(__file__).resolve().parent.parent / "scores"
    scores_dir.mkdir(exist_ok=True)
    (scores_dir / "chorale.musicxml").write_text(chorale(), encoding="utf-8")
    (scores_dir / "march-fragment.musicxml").write_text(march(), encoding="utf-8")
    (scores_dir / "pops-fragment.musicxml").write_text(pops(), encoding="utf-8")
    print("wrote scores/chorale.musicxml, scores/march-fragment.musicxml "
          "and scores/pops-fragment.musicxml")


if __name__ == "__main__":
    main()
