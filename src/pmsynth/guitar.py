"""ギターの物理モデル。

弦を1本の単純な輪としてではなく、次の部品の集まりとして描く。

- 弦そのもの: 基本の音と、その上の細かい音（倍音）の集まり。
  弦には太さと硬さがあるため、高い倍音ほど少しだけ音程が高くなる。
  高い倍音ほど早く消える。
- 弦の揺れ方: 弦は表板に近づく向きと、表板に沿う向きの2方向に揺れる。
  2方向で音程と消え方がわずかに違うため、音量がゆっくり波打ち、
  最初に速く、後でゆっくり消える二段の減衰になる。
- 弾く瞬間: ピックや指が弦を引いて離す。弾く場所で倍音の出方が変わり、
  ピックが弦をこする短い雑音と、指の腹の柔らかさが音の入りを決める。
  強く弾くと弦の張りが一瞬増えて、音程が少し高く始まって戻る。
- 他の弦の共鳴: 弾いていない開放弦も、合う音が鳴ると小さく一緒に震える。
- アコースティックの胴: サウンドホールの中の空気と表板が、
  それぞれ決まった高さでよく震える。低音の膨らみはここから来る。
- エレキの拾い方とアンプ: ピックアップ（弦の震えを電気信号に変える
  磁石とコイル）は置かれた場所の震えを拾うため、倍音の出方が場所で変わる。
  アンプは音を何段かで少しずつ潰し、スピーカーは高すぎる音と
  低すぎる音を切り落とす。

出典:
- Karplus & Strong (1983) "Digital Synthesis of Plucked-String and
  Drum Timbres"
- Jaffe & Smith (1983) "Extensions of the Karplus-Strong
  Plucked-String Algorithm"（他の弦の共鳴、弾く位置）
- Karjalainen, Välimäki & Tolonen (1998) "Plucked-string models:
  from the Karplus-Strong algorithm to digital waveguides and beyond"
  （2方向の揺れ、弾き方の違い、弦同士の共鳴）
- Smith (1992) "Physical Modeling Using Digital Waveguides"
- Firth (1977) "Physics of the guitar at the Helmholtz and first
  top-plate resonances"（胴の中の空気と表板の震え）

数値は文献の傾向をもとに自前で決めた近似で、特定の実機の実測ではない。
"""

from __future__ import annotations

import numpy as np
from numba import njit
from scipy.signal import butter, resample_poly, sosfilt

from .audio import SAMPLE_RATE, midi_to_freq

# 開放弦（低い方から E A D G B E）
OPEN_STRINGS = (40, 45, 50, 55, 59, 64)
_SCALE_LENGTH = 0.648  # 弦の長さ（m）。一般的なギターの目安


@njit(cache=True, fastmath=True)
def _mode_bank(count, freqs, amps, taus, phases, sample_rate):
    """減衰する正弦波の集まりを描く。各音は前の2サンプルから作る。"""
    signal = np.zeros(count)
    for mode in range(freqs.shape[0]):
        omega = 2.0 * np.pi * freqs[mode] / sample_rate
        radius = np.exp(-1.0 / (taus[mode] * sample_rate))
        coeff = 2.0 * radius * np.cos(omega)
        radius_sq = radius * radius
        amp = amps[mode]
        phase = phases[mode]
        prev2 = amp * np.cos(phase)
        if count > 0:
            signal[0] += prev2
        if count > 1:
            prev1 = amp * radius * np.cos(omega + phase)
            signal[1] += prev1
            for n in range(2, count):
                value = coeff * prev1 - radius_sq * prev2
                signal[n] += value
                prev2 = prev1
                prev1 = value
    return signal


def _peaking(freq: float, gain_db: float, sample_rate: int, q: float = 1.0):
    """決まった高さの音だけを持ち上げ／下げるフィルタ。"""
    amp = 10.0 ** (gain_db / 40.0)
    omega = 2.0 * np.pi * freq / sample_rate
    alpha = np.sin(omega) / (2.0 * q)
    b = np.array([1 + alpha * amp, -2 * np.cos(omega), 1 - alpha * amp])
    a = np.array([1 + alpha / amp, -2 * np.cos(omega), 1 - alpha / amp])
    return np.array([[b[0] / a[0], b[1] / a[0], b[2] / a[0],
                      1.0, a[1] / a[0], a[2] / a[0]]])


def _infer_string(midi: int, string_midi: int | None) -> tuple[int, int, int]:
    """どの弦の何フレットかを決める。戻り値は (弦番号, 開放弦の音, フレット)。"""
    if string_midi is not None:
        index = min(range(6), key=lambda i: abs(OPEN_STRINGS[i] - string_midi))
        return index, OPEN_STRINGS[index], max(0, midi - OPEN_STRINGS[index])
    if midi in OPEN_STRINGS:
        index = OPEN_STRINGS.index(midi)
        return index, midi, 0
    candidates = [i for i, open_midi in enumerate(OPEN_STRINGS)
                  if open_midi < midi]
    index = candidates[-1] if candidates else 0
    return index, OPEN_STRINGS[index], max(0, midi - OPEN_STRINGS[index])


def _body_transfer(freqs: np.ndarray) -> np.ndarray:
    """アコースティックの胴が、音の高さごとにどれだけ鳴るか。

    サウンドホールの中の空気（約98Hz）、表板全体の震え（約185Hz）、
    表板が左右・上下に分かれて震える形（約320Hz、約410Hz）などで
    よく鳴り、それ以外では控えめになる。
    """
    modes = [
        (98.0, 1.15, 0.16),    # 胴の中の空気
        (185.0, 0.95, 0.20),   # 表板全体
        (320.0, 0.45, 0.28),   # 表板が左右に分かれる形
        (410.0, 0.40, 0.30),   # 表板が上下に分かれる形
        (560.0, 0.30, 0.38),
        (760.0, 0.24, 0.45),
        (1050.0, 0.18, 0.55),
        (1500.0, 0.12, 0.70),
    ]
    log_freq = np.log2(np.maximum(freqs, 20.0))
    transfer = np.full(freqs.shape, 0.58)
    for center, gain, width in modes:
        transfer += gain * np.exp(-0.5 * ((log_freq - np.log2(center))
                                          / width) ** 2)
    # 低すぎる音は胴から外へ出にくく、高すぎる音は表板が追いつかない
    transfer *= (freqs / (freqs + 70.0)) ** 0.45
    transfer *= 1.0 / (1.0 + (freqs / 9500.0) ** 2)
    return transfer


def _pickup_transfer(freqs: np.ndarray, pickup: str) -> np.ndarray:
    """ピックアップとケーブルの電気的な色付け。

    コイルとケーブルが、決まった高さ（数kHz）で音を持ち上げ、
    それより上を急に落とす。
    """
    peak = {"bridge": 3900.0, "middle": 3500.0, "neck": 3100.0}.get(
        pickup, 3900.0)
    resonance = 1.0 + 0.85 * np.exp(
        -0.5 * (np.log2(np.maximum(freqs, 20.0) / peak) / 0.32) ** 2)
    rolloff = 1.0 / np.sqrt(1.0 + (freqs / (peak * 1.45)) ** 4)
    return resonance * rolloff


def _sympathetic_modes(freq: float, played_string: int, kind: str,
                       velocity: float, mute: bool, palm_mute: bool,
                       rng: np.random.Generator):
    """弾いていない開放弦が小さく一緒に震える分。

    鳴っている音の倍音と合う開放弦ほど、遅れて小さく鳴り出す。
    """
    if mute:
        return [], [], [], []
    base = 0.030 if kind == "acoustic" else 0.014
    if palm_mute:
        base *= 0.35
    freqs, amps, taus, phases = [], [], [], []
    for index, open_midi in enumerate(OPEN_STRINGS):
        if index == played_string:
            continue
        open_freq = midi_to_freq(open_midi)
        for harmonic in (1, 2):
            target = open_freq * harmonic
            # 鳴っている音の倍音とどれだけ合うか
            cents = min(
                abs(1200.0 * np.log2((n * freq) / target))
                for n in range(1, 9))
            coupling = np.exp(-(cents / 38.0) ** 2)
            if coupling < 0.08:
                continue
            amp = base * velocity * coupling / harmonic
            phase = rng.uniform(0.0, 2.0 * np.pi)
            decay = 0.85 if kind == "acoustic" else 1.15
            # 遅れて鳴り出す形は、速く消える分を引くことで作る
            freqs += [target, target]
            amps += [amp, -amp]
            taus += [decay, 0.13]
            phases += [phase, phase]
    return freqs, amps, taus, phases


def _string_modes(midi: int, kind: str, velocity: float, excitation: str,
                  mute: bool, palm_mute: bool, string_midi: int | None,
                  pickup: str, sympathetic: bool, seed: int):
    """弦の倍音の集まり（高さ、大きさ、消える速さ、位相）を作る。"""
    rng = np.random.default_rng(seed)
    freq = midi_to_freq(midi)
    string_index, _open_midi, fret = _infer_string(midi, string_midi)
    sounding_length = _SCALE_LENGTH * 2.0 ** (-fret / 12.0)
    wound = string_index < 3  # 低い3弦は巻弦で、高い3弦は裸の弦

    # 弾く場所。ブリッジ（弦を支える部品）からの距離で決める。
    # ブリッジに近いほど明るく、真ん中に近いほど丸い。
    if excitation == "finger":
        pluck_distance = 0.165
        target_ratio = 0.24
        contact_width = 0.009      # 指の腹の柔らかさ
        hardness_hz = 5200.0 + 2600.0 * velocity
    else:
        pluck_distance = 0.105 if kind == "acoustic" else 0.085
        target_ratio = 0.16 if kind == "acoustic" else 0.13
        contact_width = 0.0014     # ピックの薄さ
        hardness_hz = 8200.0 + 6200.0 * velocity
    # 高いフレットでは手の位置も弦の短さに合わせて寄るため、
    # 距離そのものではなく、弦の長さに対する割合に近づける。
    pluck_ratio = min(0.45 * (pluck_distance / sounding_length)
                      + 0.55 * target_ratio, 0.38)

    # 基本の音が消えるまでの時間。低い弦ほど長く、押さえた音ほど短い。
    if kind == "acoustic":
        t60 = 4.6 - 0.34 * string_index
    else:
        t60 = 4.9 - 0.36 * string_index
    t60 *= 0.82 + 0.35 * velocity
    t60 *= np.exp(-0.016 * fret)
    if fret == 0:
        t60 *= 1.16                # 開放弦はよく鳴る
    if mute:
        t60 = 0.22
    elif palm_mute:
        t60 = min(t60, 0.85)
    tau_fundamental = t60 / 6.91

    # 弦の硬さによる、高い倍音の音程のずれ
    stiffness = (2.2e-5 if wound else 5.0e-5) * (1.0 + 0.05 * fret)
    if kind == "electric":
        stiffness *= 0.75

    partial_count = int(min(56, max(8, 12500.0 // freq)))
    numbers = np.arange(1, partial_count + 1, dtype=np.float64)
    partial_freqs = numbers * freq * np.sqrt(
        1.0 + stiffness * (numbers ** 2 - 1.0))

    # 弾く場所で節になる倍音は出ない。指やピックの幅でも高音が丸まる。
    pluck_shape = np.abs(np.sin(np.pi * numbers * pluck_ratio))
    pluck_shape = 0.10 + 0.90 * pluck_shape
    width_shape = np.abs(np.sinc(numbers * contact_width / sounding_length))
    hardness_shape = np.exp(-0.5 * (partial_freqs / hardness_hz) ** 2)
    # 弦を引いて離した形そのものは高い倍音が弱いが、ブリッジや
    # ピックアップが拾うのは弦の動きの速さなので、1段明るくなる。
    amps = pluck_shape * width_shape * hardness_shape / numbers ** 0.78
    if excitation == "finger":
        amps *= 1.0 / numbers ** 0.18

    if kind == "acoustic":
        amps *= _body_transfer(partial_freqs)
    else:
        # ピックアップの場所で節になる倍音は拾えない
        pickup_distance = {"bridge": 0.052, "middle": 0.105,
                           "neck": 0.158}.get(pickup, 0.052)
        pickup_ratio = min(pickup_distance / sounding_length, 0.45)
        pickup_shape = np.abs(np.sin(np.pi * numbers * pickup_ratio))
        amps *= (0.22 + 0.78 * pickup_shape)
        amps *= _pickup_transfer(partial_freqs, pickup)

    # 高い倍音ほど早く消える。ミュートでは手が触れて全体が速く消え、
    # 特に高い音が先に消えて、低い「ぼん」という芯だけが残る。
    loss = 0.55 if kind == "acoustic" else 0.38
    if mute:
        loss = 26.0
    elif palm_mute:
        loss = 7.0
    taus = 1.0 / (1.0 / tau_fundamental
                  + loss * (partial_freqs / 1000.0) ** 1.55)

    freqs_out, amps_out, taus_out, phases_out = [], [], [], []
    # 2方向の揺れ。表板に近づく向きは胴にエネルギーを渡して速く消え、
    # 表板に沿う向きは長く残る。音程もわずかに違う。
    split_cents = (2.6 if kind == "acoustic" else 1.4) \
        * (0.7 + 0.1 * string_index)
    polarizations = [
        (0.74, 0.72, 0.0),                    # 表板に近づく向き
        (0.52, 1.28, split_cents),            # 表板に沿う向き
    ]
    for amp_scale, tau_scale, cents in polarizations:
        freqs_out.extend(partial_freqs * 2.0 ** (cents / 1200.0))
        amps_out.extend(amps * amp_scale)
        taus_out.extend(taus * tau_scale)
        phases_out.extend(
            -np.pi * numbers * pluck_ratio
            + rng.normal(0.0, 0.16, size=numbers.shape))

    # 弦の長さ方向の震え。弾いた直後にだけ出る、少し金属的な成分。
    if not mute:
        longitudinal = 1750.0 + 260.0 * string_index + 18.0 * fret
        for ratio, amp in ((1.0, 0.020), (1.71, 0.011), (2.63, 0.006)):
            freqs_out.append(longitudinal * ratio)
            amps_out.append(amp * velocity
                            * (1.0 if kind == "electric" else 0.55))
            taus_out.append(0.055)
            phases_out.append(rng.uniform(0.0, 2.0 * np.pi))

    if sympathetic:
        extra = _sympathetic_modes(freq, string_index, kind, velocity,
                                   mute, palm_mute, rng)
        for target, values in zip(
                (freqs_out, amps_out, taus_out, phases_out), extra):
            target.extend(values)

    return (np.array(freqs_out), np.array(amps_out), np.array(taus_out),
            np.array(phases_out), string_index, fret)


def _pick_transient(count: int, kind: str, excitation: str, velocity: float,
                    mute: bool, palm_mute: bool, fretted: bool,
                    sample_rate: int, seed: int) -> np.ndarray:
    """ピックや指が弦に触れる短い雑音と、フレットに触れる音。"""
    rng = np.random.default_rng(seed + 7919)
    signal = np.zeros(count)
    noise = rng.standard_normal(count)
    t = np.arange(count) / sample_rate
    if excitation == "finger":
        # 指の腹の柔らかい当たり
        burst = sosfilt(butter(2, [180, 1800], btype="band",
                               fs=sample_rate, output="sos"), noise)
        signal += burst * np.exp(-t / 0.006) * 0.30 * velocity
    else:
        # ピックが弦をこする音と、離れる瞬間の小さな「ちっ」という音
        scrape = sosfilt(butter(2, [900, 6500], btype="band",
                                fs=sample_rate, output="sos"), noise)
        signal += scrape * np.exp(-t / 0.0045) * 0.46 * velocity
        click = sosfilt(butter(2, 4200, btype="high",
                               fs=sample_rate, output="sos"),
                        rng.standard_normal(count))
        signal += click * np.exp(-t / 0.0016) * 0.28 * velocity
    if fretted and velocity > 0.45:
        # 強く弾くと弦がフレットに当たって、短く金属的に鳴る
        buzz = sosfilt(butter(2, [2200, 7800], btype="band",
                              fs=sample_rate, output="sos"),
                       rng.standard_normal(count))
        strength = (velocity - 0.45) * (0.5 if mute else 0.28)
        signal += buzz * np.exp(-t / (0.018 if mute else 0.035)) * strength
    if mute or palm_mute:
        # 手で押さえた弦の、音程のない「ちゃっ」という打撃音
        slap = sosfilt(butter(2, [500, 5200], btype="band",
                              fs=sample_rate, output="sos"),
                       rng.standard_normal(count))
        signal += slap * np.exp(-t / 0.011) * 0.42 * velocity
        thump = sosfilt(butter(2, 240, btype="low",
                               fs=sample_rate, output="sos"),
                        rng.standard_normal(count))
        signal += thump * np.exp(-t / 0.028) * 0.55 * velocity
    return signal


def _body_knock(count: int, velocity: float, excitation: str,
                sample_rate: int, seed: int) -> np.ndarray:
    """弾いた力がブリッジから胴へ伝わり、胴が短く鳴る分。"""
    rng = np.random.default_rng(seed + 104729)
    modes = [(98.0, 0.20, 0.34), (185.0, 0.16, 0.26), (320.0, 0.08, 0.16),
             (410.0, 0.07, 0.13), (560.0, 0.045, 0.09), (760.0, 0.03, 0.06)]
    freqs = np.array([m[0] for m in modes])
    amps = np.array([m[1] for m in modes]) * velocity \
        * (0.65 if excitation == "finger" else 1.0)
    taus = np.array([m[2] for m in modes])
    phases = rng.uniform(0.0, 2.0 * np.pi, size=len(modes))
    return _mode_bank(count, freqs, amps, taus, phases, sample_rate)


def _pitch_drift(signal: np.ndarray, velocity: float, kind: str,
                 sample_rate: int, vibrato_cents: float = 0.0) -> np.ndarray:
    """強く弾いた直後の音程の寄りと、指のビブラート。

    弦を大きく引くと張りが増えて音程が少し高く始まり、震えが
    小さくなるにつれて戻る。時間をわずかに伸び縮みさせて表す。
    """
    count = signal.size
    t = np.arange(count) / sample_rate
    cents = (7.0 + 20.0 * velocity ** 2) * (1.15 if kind == "acoustic"
                                            else 0.9)
    drift_tau = 0.16
    # 音程の寄りを積分した、読み出し位置の進み
    advance = (cents / 1200.0) * np.log(2.0) * drift_tau \
        * (1.0 - np.exp(-t / drift_tau))
    if vibrato_cents:
        onset = 1.0 / (1.0 + np.exp(-(t - 0.28) / 0.09))
        advance = advance + onset * (vibrato_cents / 1200.0) * np.log(2.0) \
            * np.sin(2.0 * np.pi * 5.4 * t) / (2.0 * np.pi * 5.4)
    positions = np.arange(count) + advance * sample_rate
    return np.interp(positions, np.arange(count), signal,
                     left=signal[0], right=0.0)


def _amplifier(signal: np.ndarray, velocity: float, drive: float | None,
               mute: bool, palm_mute: bool, sample_rate: int) -> np.ndarray:
    """アンプとスピーカー。

    アンプは音を何段かで少しずつ潰す。1段で強く潰すより、
    段の間に低音と高音を整える方が、実機らしい粘りになる。
    スピーカーは低すぎる音と高すぎる音を切り落とし、
    決まった高さで少し膨らむ。
    """
    if drive is None:
        drive = 0.16 + 0.62 * velocity
    drive = float(np.clip(drive, 0.0, 2.2))
    if mute:
        drive *= 0.45
    elif palm_mute:
        drive *= 0.65
    # 潰す処理で生まれる高すぎる成分が折り返さないよう、2倍の細かさで計算する
    up = resample_poly(signal, 2, 1)
    sr2 = sample_rate * 2
    up = sosfilt(butter(2, 72, btype="high", fs=sr2, output="sos"), up)
    stages = [(0.75 + 1.15 * drive, 5200.0), (0.8 + 1.55 * drive, 4300.0),
              (0.7 + 0.9 * drive, 3600.0)]
    for gain, cutoff in stages:
        # 少しだけ非対称に潰すと、偶数倍音が出て温かくなる
        shaped = up + 0.10 * up ** 2
        up = np.tanh(gain * shaped) / np.tanh(gain * 0.55)
        up = sosfilt(butter(1, cutoff, btype="low", fs=sr2, output="sos"), up)
        up = sosfilt(butter(1, 58, btype="high", fs=sr2, output="sos"), up)
    # スピーカーと箱の色付け
    up = sosfilt(_peaking(118.0, 2.6, sr2, q=0.9), up)
    up = sosfilt(_peaking(420.0, -1.8, sr2, q=0.8), up)
    up = sosfilt(_peaking(2500.0, 2.2, sr2, q=0.9), up)
    up = sosfilt(butter(2, 82, btype="high", fs=sr2, output="sos"), up)
    cutoff = 2400.0 if mute else 5100.0
    up = sosfilt(butter(4, cutoff, btype="low", fs=sr2, output="sos"), up)
    out = resample_poly(up, 1, 2)
    if out.size < signal.size:
        out = np.pad(out, (0, signal.size - out.size))
    return out[:signal.size]


def render_guitar(spec, midi: int, duration: float,
                  velocity: float = 0.7, sample_rate: int = SAMPLE_RATE,
                  seed: int = 1, mute: bool = False,
                  palm_mute: bool = False, excitation: str | None = None,
                  string_midi: int | None = None, pickup: str = "bridge",
                  drive: float | None = None, vibrato_cents: float = 0.0,
                  sympathetic: bool = True, body_scale: float = 1.0
                  ) -> np.ndarray:
    """ギター1音。

    excitationは "pick"（ピック）か "finger"（指）。
    muteは手で押さえた短いカッティング、palm_muteは手のひらで
    弦の根元を押さえた、鈍く締まった音。
    """
    kind = spec.guitar_kind or "acoustic"
    if excitation is None:
        excitation = "pick"
    velocity = float(np.clip(velocity, 0.05, 1.0))
    count = int(duration * sample_rate)
    freqs, amps, taus, phases, _string_index, fret = _string_modes(
        midi, kind, velocity, excitation, mute, palm_mute, string_midi,
        pickup, sympathetic, seed)
    string_signal = _mode_bank(count, freqs, amps, taus, phases, sample_rate)
    string_signal = _pitch_drift(string_signal, velocity, kind,
                                 sample_rate, vibrato_cents)
    signal = string_signal
    if kind == "acoustic":
        signal = signal + body_scale * _body_knock(
            count, velocity, excitation, sample_rate, seed)
        signal = sosfilt(butter(2, 58, btype="high", fs=sample_rate,
                                output="sos"), signal)
        cutoff = 2600.0 if mute else 10500.0
        signal = sosfilt(butter(2, cutoff, btype="low", fs=sample_rate,
                                output="sos"), signal)
    signal = signal + _pick_transient(
        count, kind, excitation, velocity, mute, palm_mute, fret > 0,
        sample_rate, seed)
    if kind == "electric":
        signal = _amplifier(signal, velocity, drive, mute, palm_mute,
                            sample_rate)
    # 強く弾くほど大きく、少し明るく。音量は弦の振れ幅にほぼ比例する。
    scale = 0.31 if kind == "acoustic" else 0.30
    if excitation == "finger":
        scale *= 0.86
    return signal * scale * (0.22 + 0.78 * velocity)


def render_guitar_chord(spec, midis: list[int], duration: float,
                        velocity: float = 0.7,
                        sample_rate: int = SAMPLE_RATE, seed: int = 1,
                        strum_seconds: float = 0.012,
                        upstroke: bool = False, mute: bool = False,
                        palm_mute: bool = False,
                        excitation: str | None = None,
                        drive: float | None = None) -> np.ndarray:
    """コード弾き。弦ごとに当たる時刻と強さが少しずつ違う。

    ダウンストロークは低い弦から、アップストロークは高い弦から当たる。
    最初と最後の弦が少し強く、真ん中は控えめになるのが自然な形。
    """
    kind = spec.guitar_kind or "acoustic"
    if excitation is None:
        excitation = "pick"
    rng = np.random.default_rng(seed + 31337)
    order = list(reversed(range(len(midis)))) if upstroke \
        else list(range(len(midis)))
    # 弦ごとの時刻。間隔は一定ではなく、少し揺れる。
    starts = [0.0]
    for _ in range(len(midis) - 1):
        starts.append(starts[-1] + strum_seconds
                      * float(rng.uniform(0.72, 1.32)))
    total = int((duration + (starts[-1] if starts else 0.0)) * sample_rate)
    signal = np.zeros(total)
    for position, index in enumerate(order):
        accent = 1.0
        if len(midis) > 2:
            edge = min(position, len(midis) - 1 - position)
            accent = 1.0 if edge == 0 else 0.86
        one_velocity = float(np.clip(
            velocity * accent * rng.uniform(0.92, 1.05), 0.05, 1.0))
        one = render_guitar(
            spec, midis[index], duration, one_velocity, sample_rate,
            seed=seed + index * 17, mute=mute, palm_mute=palm_mute,
            excitation=excitation, drive=drive,
            sympathetic=False, body_scale=0.55)
        start = int(starts[position] * sample_rate)
        end = min(total, start + one.size)
        signal[start:end] += one[:end - start] / np.sqrt(len(midis))
    # 弾いていない開放弦の共鳴を、コード全体に対して一度だけ足す
    if not mute and midis:
        played = {_infer_string(midi, None)[0] for midi in midis}
        freqs, amps, taus, phases = [], [], [], []
        for midi in midis:
            string_index, _open, _fret = _infer_string(midi, None)
            extra = _sympathetic_modes(midi_to_freq(midi), string_index,
                                       kind, velocity, mute, palm_mute, rng)
            for target, values in zip((freqs, amps, taus, phases), extra):
                target.extend(values)
        # 同じ開放弦が重なって鳴りすぎないよう、控えめに足す
        if freqs:
            sympathetic_signal = _mode_bank(
                total, np.array(freqs), np.array(amps) * 0.35,
                np.array(taus), np.array(phases), sample_rate)
            if kind == "electric":
                sympathetic_signal = _amplifier(
                    sympathetic_signal, velocity, drive, mute, palm_mute,
                    sample_rate)
            signal += sympathetic_signal * (0.31 if kind == "acoustic" else 0.30) \
                * (0.22 + 0.78 * velocity)
    return signal
