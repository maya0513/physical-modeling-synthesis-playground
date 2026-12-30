"""MusicXMLの取り込み。吹奏楽の楽譜を描画できる範囲で読む。

読むもの:
- パートと楽器名（日本語・英語のキーワードで楽器を特定する）
- 移調（attributes/transpose）: 書かれた音高と実音の両方を保持する
- 音符、休符、和音（chord）、タイ、付点（durationに含まれる前提）
- 強弱記号とヘアピン（wedge）: 音符ごとの強弱レベルに展開する
- アーティキュレーション（スタッカート、アクセント、テヌート等）、スラー、フェルマータ
- テンポ（metronome / sound tempo）: 拍から秒への変換表を作る
- 打楽器の無音程音符（unpitched）
- direction の words による注記（例: "vib:0.8"、"mute"、"flutter"）。
  演奏変換層への上書きとして保持する。

読まないもの: レイアウト、歌詞、運指、装飾音の実音化（graceは長さ0で保持）、
繰り返し記号の展開（repeatは未対応。展開済みの楽譜を与えること）。
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path


# 強弱記号から 0..1 のレベルへ。pp=0.18 から fff=1.0。
DYNAMIC_LEVELS = {
    "pppp": 0.08, "ppp": 0.12, "pp": 0.18, "p": 0.32, "mp": 0.45,
    "mf": 0.58, "f": 0.72, "ff": 0.88, "fff": 1.0, "ffff": 1.0,
    "sfz": 0.9, "sf": 0.85, "fp": 0.6,
}
DEFAULT_DYNAMIC = DYNAMIC_LEVELS["mf"]

_STEP_TO_SEMITONE = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}

# パート名・楽器名のキーワードから楽器キーへ。長いキーワードを先に見る。
_INSTRUMENT_KEYWORDS: list[tuple[str, str]] = [
    ("bass clarinet", "bass_clarinet"), ("バスクラリネット", "bass_clarinet"),
    ("baritone sax", "baritone_sax"), ("バリトンサックス", "baritone_sax"),
    ("tenor sax", "tenor_sax"), ("テナーサックス", "tenor_sax"),
    ("alto sax", "alto_sax"), ("アルトサックス", "alto_sax"),
    ("soprano sax", "soprano_sax"), ("ソプラノサックス", "soprano_sax"),
    ("piccolo", "piccolo"), ("ピッコロ", "piccolo"),
    ("flute", "flute"), ("フルート", "flute"),
    ("oboe", "oboe"), ("オーボエ", "oboe"),
    ("bassoon", "bassoon"), ("ファゴット", "bassoon"),
    ("clarinet", "clarinet"), ("クラリネット", "clarinet"),
    ("saxophone", "alto_sax"), ("サックス", "alto_sax"),
    ("trumpet", "trumpet"), ("トランペット", "trumpet"), ("cornet", "trumpet"),
    ("horn", "horn"), ("ホルン", "horn"),
    ("trombone", "trombone"), ("トロンボーン", "trombone"),
    ("euphonium", "euphonium"), ("ユーフォニアム", "euphonium"),
    ("tuba", "tuba"), ("チューバ", "tuba"),
    ("timpani", "timpani"), ("ティンパニ", "timpani"),
    ("snare", "snare_drum"), ("スネア", "snare_drum"),
    ("bass drum", "bass_drum"), ("バスドラム", "bass_drum"), ("大太鼓", "bass_drum"),
    ("cymbal", "cymbals"), ("シンバル", "cymbals"),
    ("glockenspiel", "glockenspiel"), ("グロッケン", "glockenspiel"),
    ("xylophone", "xylophone"), ("シロフォン", "xylophone"),
    ("marimba", "marimba"), ("マリンバ", "marimba"),
    ("vibraphone", "vibraphone"), ("ヴィブラフォン", "vibraphone"),
    ("chimes", "chimes"), ("チューブラーベル", "chimes"),
    ("triangle", "triangle"), ("トライアングル", "triangle"),
    ("tambourine", "tambourine"), ("タンバリン", "tambourine"),
    ("electric guitar", "electric_guitar"), ("エレキギター", "electric_guitar"),
    ("acoustic guitar", "acoustic_guitar"),
    ("アコースティックギター", "acoustic_guitar"),
    ("guitar", "acoustic_guitar"), ("ギター", "acoustic_guitar"),
    ("hi-hat", "hi_hat"), ("hihat", "hi_hat"), ("ハイハット", "hi_hat"),
    ("ride cymbal", "ride_cymbal"), ("ライドシンバル", "ride_cymbal"),
    ("percussion", "snare_drum"), ("打楽器", "snare_drum"),
]


def identify_instrument(name: str) -> str | None:
    lowered = name.lower()
    for keyword, key in _INSTRUMENT_KEYWORDS:
        if keyword in lowered or keyword in name:
            return key
    return None


@dataclass
class Note:
    part_id: str
    midi_written: int | None  # 休符は None
    midi_sounding: int | None
    start_beat: float
    duration_beats: float
    dynamic: float = DEFAULT_DYNAMIC
    articulations: frozenset[str] = frozenset()
    slur_start: bool = False
    slur_stop: bool = False
    tie_start: bool = False
    tie_stop: bool = False
    fermata: bool = False
    grace: bool = False
    voice: int = 1


@dataclass
class Annotation:
    part_id: str
    start_beat: float
    text: str


@dataclass
class Part:
    part_id: str
    name: str
    instrument: str | None
    transpose_semitones: int = 0
    notes: list[Note] = field(default_factory=list)
    annotations: list[Annotation] = field(default_factory=list)


@dataclass
class Score:
    title: str
    parts: list[Part]
    tempo_map: list[tuple[float, float]]  # (開始拍, BPM)
    total_beats: float

    def beat_to_seconds(self, beat: float) -> float:
        seconds = 0.0
        points = sorted(self.tempo_map) or [(0.0, 120.0)]
        for index, (start, bpm) in enumerate(points):
            end = points[index + 1][0] if index + 1 < len(points) else None
            if beat <= start:
                break
            span = beat - start if end is None else min(beat, end) - start
            if span > 0:
                seconds += span * 60.0 / bpm
        return seconds

    @property
    def duration_seconds(self) -> float:
        return self.beat_to_seconds(self.total_beats)


def _text(element: ET.Element | None, path: str) -> str | None:
    if element is None:
        return None
    found = element.find(path)
    return found.text.strip() if found is not None and found.text else None


def _pitch_to_midi(note_el: ET.Element) -> int | None:
    pitch = note_el.find("pitch")
    if pitch is not None:
        step = _text(pitch, "step")
        octave = _text(pitch, "octave")
        alter = _text(pitch, "alter")
        if step is None or octave is None:
            return None
        return (int(octave) + 1) * 12 + _STEP_TO_SEMITONE[step] + int(float(alter or 0))
    unpitched = note_el.find("unpitched")
    if unpitched is not None:
        step = _text(unpitched, "display-step") or "C"
        octave = _text(unpitched, "display-octave") or "4"
        return (int(octave) + 1) * 12 + _STEP_TO_SEMITONE[step]
    return None


def parse_musicxml(path: str | Path) -> Score:
    root = ET.parse(path).getroot()
    # 名前空間付きMusicXMLにも対応する
    for element in root.iter():
        if "}" in element.tag:
            element.tag = element.tag.split("}", 1)[1]

    title = _text(root, "work/work-title") or _text(root, "movement-title") or Path(path).stem

    part_names: dict[str, tuple[str, str | None]] = {}
    for score_part in root.findall("part-list/score-part"):
        part_id = score_part.get("id", "")
        name = _text(score_part, "part-name") or part_id
        instrument_name = _text(score_part, "score-instrument/instrument-name") or ""
        instrument = identify_instrument(instrument_name) or identify_instrument(name)
        part_names[part_id] = (name, instrument)

    tempo_map: list[tuple[float, float]] = []
    parts: list[Part] = []
    total_beats = 0.0

    for part_el in root.findall("part"):
        part_id = part_el.get("id", "")
        name, instrument = part_names.get(part_id, (part_id, identify_instrument(part_id)))
        part = Part(part_id=part_id, name=name, instrument=instrument)
        divisions = 1.0
        position = 0.0  # 拍
        dynamic = DEFAULT_DYNAMIC
        wedge: tuple[str, float, float] | None = None  # (種別, 開始拍, 開始レベル)
        pending_dynamics: list[tuple[float, float]] = []  # (拍, レベル) ヘアピン解決用
        raw_notes: list[Note] = []
        last_duration = 0.0

        for measure in part_el.findall("measure"):
            measure_start = position
            cursor = position
            furthest = position
            for child in measure:
                if child.tag == "attributes":
                    div = _text(child, "divisions")
                    if div:
                        divisions = float(div)
                    transpose = child.find("transpose")
                    if transpose is not None:
                        chromatic = _text(transpose, "chromatic")
                        octave_change = _text(transpose, "octave-change")
                        part.transpose_semitones = (
                            int(float(chromatic or 0)) + 12 * int(float(octave_change or 0))
                        )
                elif child.tag == "direction":
                    sound = child.find("sound")
                    if sound is not None and sound.get("tempo"):
                        tempo_map.append((cursor, float(sound.get("tempo"))))
                    metronome = child.find("direction-type/metronome")
                    if metronome is not None:
                        per_minute = _text(metronome, "per-minute")
                        beat_unit = _text(metronome, "beat-unit") or "quarter"
                        if per_minute:
                            factor = {"half": 2.0, "quarter": 1.0, "eighth": 0.5}.get(beat_unit, 1.0)
                            tempo_map.append((cursor, float(per_minute) * factor))
                    dynamics_el = child.find("direction-type/dynamics")
                    if dynamics_el is not None and len(dynamics_el):
                        mark = dynamics_el[0].tag
                        if mark in DYNAMIC_LEVELS:
                            dynamic = DYNAMIC_LEVELS[mark]
                            pending_dynamics.append((cursor, dynamic))
                    wedge_el = child.find("direction-type/wedge")
                    if wedge_el is not None:
                        wedge_type = wedge_el.get("type")
                        if wedge_type in ("crescendo", "diminuendo"):
                            wedge = (wedge_type, cursor, dynamic)
                        elif wedge_type == "stop" and wedge is not None:
                            kind, start_beat, start_level = wedge
                            end_level = dynamic if dynamic != start_level else (
                                min(1.0, start_level + 0.25) if kind == "crescendo"
                                else max(0.08, start_level - 0.25)
                            )
                            pending_dynamics.append((start_beat, start_level))
                            pending_dynamics.append((cursor, end_level))
                            dynamic = end_level
                            wedge = None
                    words = _text(child, "direction-type/words")
                    if words:
                        part.annotations.append(Annotation(part_id, cursor, words))
                elif child.tag == "note":
                    grace = child.find("grace") is not None
                    duration_text = _text(child, "duration")
                    duration = float(duration_text) / divisions if duration_text and not grace else 0.0
                    is_chord = child.find("chord") is not None
                    start = cursor - (last_duration if is_chord else 0.0)
                    articulations = frozenset(
                        el.tag for el in child.findall("notations/articulations/*")
                    )
                    slurs = child.findall("notations/slur")
                    ties = {el.get("type") for el in child.findall("tie")}
                    midi_written = _pitch_to_midi(child)
                    raw_notes.append(Note(
                        part_id=part_id,
                        midi_written=midi_written,
                        midi_sounding=(midi_written + part.transpose_semitones
                                       if midi_written is not None else None),
                        start_beat=start,
                        duration_beats=duration,
                        articulations=articulations,
                        slur_start=any(el.get("type") == "start" for el in slurs),
                        slur_stop=any(el.get("type") == "stop" for el in slurs),
                        tie_start="start" in ties,
                        tie_stop="stop" in ties,
                        fermata=child.find("notations/fermata") is not None,
                        grace=grace,
                        voice=int(_text(child, "voice") or 1),
                    ))
                    if not is_chord and not grace:
                        cursor += duration
                        last_duration = duration
                    furthest = max(furthest, cursor)
                elif child.tag == "backup":
                    dur = _text(child, "duration")
                    if dur:
                        cursor -= float(dur) / divisions
                elif child.tag == "forward":
                    dur = _text(child, "duration")
                    if dur:
                        cursor += float(dur) / divisions
                        furthest = max(furthest, cursor)
            position = max(furthest, measure_start)
            total_beats = max(total_beats, position)

        # 強弱レベルを音符に割り当てる。ヘアピンの区間は線形補間する。
        pending_dynamics.sort()
        for note in raw_notes:
            level = DEFAULT_DYNAMIC
            for index, (beat, value) in enumerate(pending_dynamics):
                if note.start_beat < beat:
                    if index > 0:
                        prev_beat, prev_value = pending_dynamics[index - 1]
                        if beat > prev_beat:
                            ratio = (note.start_beat - prev_beat) / (beat - prev_beat)
                            level = prev_value + (value - prev_value) * ratio
                    break
                level = value
            note.dynamic = level
        part.notes = [n for n in raw_notes if n.midi_sounding is not None]
        parts.append(part)

    # テンポは全パート共通。同じ拍の重複を取り除く。
    deduped: dict[float, float] = {}
    for beat, bpm in tempo_map:
        deduped.setdefault(beat, bpm)
    tempo = sorted(deduped.items()) or [(0.0, 120.0)]
    if tempo[0][0] > 0:
        tempo.insert(0, (0.0, tempo[0][1]))
    return Score(title=title, parts=parts, tempo_map=tempo, total_beats=total_beats)


_ANNOTATION_PATTERN = re.compile(r"(\w+)(?::([0-9.]+|[a-z_]+))?")


def parse_annotation(text: str) -> dict[str, float | bool | str]:
    """words注記を解釈する。

    例: "mute vib:0.8" -> {"mute": True, "vib": 0.8}
        "role:melody players:1" -> {"role": "melody", "players": 1.0}
    """
    result: dict[str, float | bool | str] = {}
    for key, value in _ANNOTATION_PATTERN.findall(text.lower()):
        if not value:
            result[key] = True
        elif value[0].isdigit() or value[0] == ".":
            result[key] = float(value)
        else:
            result[key] = value
    return result


# General MIDIプログラム番号（0始まり）から楽器キーへ
_GM_PROGRAMS = {
    9: "glockenspiel", 12: "marimba", 13: "xylophone", 14: "chimes",
    24: "acoustic_guitar", 25: "acoustic_guitar",
    26: "electric_guitar", 27: "electric_guitar", 28: "electric_guitar",
    29: "electric_guitar", 30: "electric_guitar", 31: "electric_guitar",
    47: "timpani", 56: "trumpet", 57: "trombone", 58: "tuba",
    59: "trumpet", 60: "horn", 61: "horn", 64: "soprano_sax",
    65: "alto_sax", 66: "tenor_sax", 67: "baritone_sax", 68: "oboe",
    69: "oboe", 70: "bassoon", 71: "clarinet", 72: "piccolo", 73: "flute",
}
_GM_PERCUSSION = {
    35: "bass_drum", 36: "bass_drum", 38: "snare_drum", 40: "snare_drum",
    42: "hi_hat", 44: "hi_hat", 46: "hi_hat", 51: "ride_cymbal",
    49: "cymbals", 57: "cymbals", 54: "tambourine", 81: "triangle",
}


def _read_vlq(data: bytes, position: int) -> tuple[int, int]:
    value = 0
    while True:
        byte = data[position]
        position += 1
        value = (value << 7) | (byte & 0x7F)
        if not byte & 0x80:
            return value, position


def parse_midi(path: str | Path) -> Score:
    """Standard MIDI Fileを読む補助入力。強弱はベロシティから取る。

    トラック名があれば楽器特定に使い、無ければGMプログラム番号、
    チャンネル10（0始まり9）は打楽器のノート番号で特定する。
    スラーやアーティキュレーションはMIDIに無いため付かない。
    """
    data = Path(path).read_bytes()
    if data[:4] != b"MThd":
        raise ValueError("not a Standard MIDI File")
    header_length = int.from_bytes(data[4:8], "big")
    track_count = int.from_bytes(data[10:12], "big")
    division = int.from_bytes(data[12:14], "big")
    if division & 0x8000:
        raise ValueError("SMPTE division is not supported")
    position = 8 + header_length
    tempo_map: list[tuple[float, float]] = []
    parts: dict[tuple[int, int, str], Part] = {}
    total_beats = 0.0

    for _ in range(track_count):
        if data[position:position + 4] != b"MTrk":
            break
        track_length = int.from_bytes(data[position + 4:position + 8], "big")
        track_end = position + 8 + track_length
        position += 8
        tick = 0
        running_status = 0
        track_name = ""
        programs: dict[int, int] = {}
        open_notes: dict[tuple[int, int], tuple[int, int]] = {}
        while position < track_end:
            delta, position = _read_vlq(data, position)
            tick += delta
            status = data[position]
            if status & 0x80:
                position += 1
                if status < 0xF0:
                    running_status = status
            else:
                status = running_status
            beat = tick / division
            total_beats = max(total_beats, beat)
            if status == 0xFF:
                meta_type = data[position]
                length, position = _read_vlq(data, position + 1)
                payload = data[position:position + length]
                position += length
                if meta_type == 0x03:
                    track_name = payload.decode("utf-8", errors="replace")
                elif meta_type == 0x51 and length == 3:
                    micros = int.from_bytes(payload, "big")
                    tempo_map.append((beat, 60_000_000 / micros))
            elif status in (0xF0, 0xF7):
                length, position = _read_vlq(data, position)
                position += length
            else:
                kind = status & 0xF0
                channel = status & 0x0F
                if kind in (0xC0, 0xD0):
                    value = data[position]
                    position += 1
                    if kind == 0xC0:
                        programs[channel] = value
                else:
                    first, second = data[position], data[position + 1]
                    position += 2
                    if kind == 0x90 and second > 0:
                        open_notes[(channel, first)] = (tick, second)
                    elif kind in (0x80, 0x90) and (channel, first) in open_notes:
                        start_tick, velocity = open_notes.pop((channel, first))
                        if channel == 9:
                            instrument = _GM_PERCUSSION.get(first, "snare_drum")
                        else:
                            instrument = (identify_instrument(track_name)
                                          or _GM_PROGRAMS.get(programs.get(channel, -1)))
                        name = track_name or instrument or f"channel {channel + 1}"
                        key = (channel, programs.get(channel, -1), instrument or name)
                        part = parts.setdefault(
                            key, Part(part_id=f"midi-{len(parts) + 1}",
                                      name=name, instrument=instrument))
                        part.notes.append(Note(
                            part_id=part.part_id,
                            midi_written=first,
                            midi_sounding=first,
                            start_beat=start_tick / division,
                            duration_beats=max((tick - start_tick) / division, 0.05),
                            dynamic=min(1.0, max(0.08, velocity / 127.0)),
                        ))
        position = track_end

    deduped: dict[float, float] = {}
    for beat, bpm in tempo_map:
        deduped.setdefault(beat, bpm)
    tempo = sorted(deduped.items()) or [(0.0, 120.0)]
    if tempo[0][0] > 0:
        tempo.insert(0, (0.0, tempo[0][1]))
    return Score(title=Path(path).stem, parts=list(parts.values()),
                 tempo_map=tempo, total_beats=total_beats)
