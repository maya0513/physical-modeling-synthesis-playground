"""お正月の音楽3曲を examples/new-year/ に置く。"""
import struct, subprocess, wave
from pathlib import Path
OUT = Path(__file__).resolve().parent.parent / "examples/new-year"
OUT.mkdir(parents=True, exist_ok=True)
TPQ = 480

def vlq(n):
    b = [n & 0x7f]; n >>= 7
    while n:
        b.append(0x80 | (n & 0x7f)); n >>= 7
    return bytes(reversed(b))

def midi(path, tracks):
    # tracks: list of (program, [(start_beat, dur_beat, note, vel)])
    chunks = []
    for prog, notes in tracks:
        ev = [(0, bytes([0xC0, prog]))]
        for s, d, n, v in notes:
            ev.append((int(s * TPQ), bytes([0x90, n, v])))
            ev.append((int((s + d) * TPQ), bytes([0x80, n, 0])))
        ev.sort(key=lambda e: e[0])
        data, last = b"", 0
        for t, msg in ev:
            data += vlq(t - last) + msg; last = t
        data += vlq(TPQ) + b"\xff\x2f\x00"
        chunks.append(b"MTrk" + struct.pack(">I", len(data)) + data)
    head = b"MThd" + struct.pack(">IHHH", 6, 1, len(chunks), TPQ)
    Path(path).write_bytes(head + b"".join(chunks))

def render(name, tracks, tempo_us):
    mid = OUT / f"{name}.mid"; wav = OUT / f"{name}.wav"
    midi(mid, tracks)
    # tempo via fluidsynth option not available; bake by scaling beats in caller
    subprocess.run(["fluidsynth", "-ni", "-F", str(wav), "-r", "44100",
                    "-g", "0.8", "/usr/share/sounds/sf3/MuseScore_General.sf3",
                    str(mid)], check=True, capture_output=True)
    with wave.open(str(wav)) as w:
        frames, params = w.readframes(w.getnframes()), w.getparams()
    import array
    a = array.array("h"); a.frombytes(frames)
    peak = max(abs(x) for x in a) or 1
    gain = 0.89 * 32767 / peak
    for i in range(len(a)):
        a[i] = int(a[i] * gain)
    with wave.open(str(wav), "wb") as w:
        w.setparams(params); w.writeframes(a.tobytes())
    print(name, round(params.nframes / params.framerate, 1), "s")


# 春の海 冒頭6小節 (国立国会図書館掲載の楽譜より, Andante 四分音符=58)
# 1拍 = 60/58秒。fluidsynth既定120bpmでは1拍0.5秒なので換算係数
U = (60/58) / 0.5
koto, shaku = [], []
# 箏: 左手 E B E の後、右手の分散。音階 E F# A B D
patterns = [
    [52, 59, 64, 66, 69, 71, 66],   # E3 B3 E4 F#4 A4 B4 F#4.
    [52, 59, 64, 66, 69, 71, 74],   # ... D5.
    [52, 59, 64, 66, 69, 71, 66],
    [52, 59, 64, 66, 69, 71, 74],
    [52, 59, 64, 69, 71, 69, 66],
    [52, 59, 64, 74, 71, 69, 66],
]
for bar, pat in enumerate(patterns):
    t = bar * 4
    for i, n in enumerate(pat):
        if i < 6:
            koto.append(((t + i * 0.25) * U, 0.9 * U, n, 70))
        else:
            koto.append(((t + 1.5) * U, 1.4 * U, n, 66))
# 尺八: 3小節目から
shaku += [
    (8 * U, 0.18 * U, 69, 80),          # 装飾音 A4
    (8.2 * U, 1.8 * U, 71, 92),         # B4
    (10 * U, 0.75 * U, 74, 92),         # D5.
    (10.75 * U, 0.25 * U, 71, 88),      # B4
    (11 * U, 0.5 * U, 69, 88),          # A4
    (11.5 * U, 0.5 * U, 71, 88),        # B4
    (12 * U, 3.4 * U, 69, 92),          # A4..
    (16 * U, 2.9 * U, 64, 90),          # E4.
    (18.75 * U, 0.25 * U, 69, 86),      # A4
    (19 * U, 0.25 * U, 71, 86),         # B4
    (19.25 * U, 0.25 * U, 74, 86),      # D5
    (19.5 * U, 0.5 * U, 76, 90),        # E5
    (20 * U, 3.4 * U, 76, 92),          # E5..
    (23.8 * U, 0.18 * U, 74, 80),       # 装飾音 D5
    (24 * U, 3.8 * U, 76, 92),          # E5
]
render("haru-no-umi", [(107, koto), (77, shaku)], 500000)

# お正月 全12小節 (幼稚園唱歌の旋律, ヘ長調)
F, G, A, C5, D, C4 = 65, 67, 69, 72, 62, 60
bars = [
    [(F,1),(G,.5),(F,.5),(G,2)],
    [(A,1),(C5,2),(A,1)],
    [(G,1),(G,1),(F,1),(G,1)],
    [(A,4)],
    [(F,.5),(F,.5),(D,.5),(D,.5),(C4,.5),(C4,.5),(C4,1)],
    [(F,.5),(F,.5),(G,.5),(G,.5),(A,2)],
    [(A,.5),(A,.5),(G,1),(F,.5),(F,.5),(F,.5),(F,.5)],
    [(G,.5),(G,.5),(A,.5),(A,.5),(C5,2)],
    [(F,1),(G,.5),(F,.5),(G,2)],
    [(A,1),(C5,1),(A,1),(A,1)],
    [(G,1),(G,1),(A,1),(G,1)],
    [(F,4)],
]
melody, bass = [], []
bass_notes = [41, 41, 48, 41, 46, 41, 41, 48, 41, 41, 48, 41]  # F F C F Bb F F C F F C F
for i, bar in enumerate(bars):
    t = i * 4
    for n, d in bar:
        melody.append((t * 0.85, d * 0.85 * 0.92, n, 92)); t += d
    bass.append((i * 4 * 0.85, 3.6 * 0.85, bass_notes[i], 60))
    bass.append(((i * 4 + 2) * 0.85, 1.8 * 0.85, bass_notes[i] + 7, 50))
render("oshogatsu", [(0, melody), (0, bass)], 500000)

# 越天楽: 雅楽譜プレイヤー (MIT) の採譜演奏を取得する
import urllib.request
url = "https://zitengxiang.github.io/gagaku-player/audio/etenraku.mp3"
urllib.request.urlretrieve(url, OUT / "etenraku.mp3")
print("etenraku.mp3")
