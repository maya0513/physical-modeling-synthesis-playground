"""吹奏楽の楽器の芯。4系統に管の形とベルの違いを載せる。

- reed: リード＋管（クラリネット、サックス、オーボエ、ファゴット）
- lip: 唇＋管（トランペット、ホルン、トロンボーン、ユーフォニアム、チューバ）
- jet: ジェット＋管（フルート、ピッコロ）
- percussion: モーダル合成＋雑音（ティンパニ、鍵盤打楽器、太鼓、シンバル）

持続音は導波管ループをnumbaで描画する。励振部の非線形関数と
ループ内低域通過フィルタで自励振動を作る形は waveguide.py と同じで、
こちらは音高・息圧の曲線をサンプル単位で受け取る合奏用。
ループ内の飽和（tanh）で振幅が頭打ちになるため、息圧は主に
明るさと安定範囲を決め、音量は演奏変換層のゲインで与える。
これは較正で分かった性質で、docs/ensemble.md に記録している。

出典: Smith (1992) "Physical Modeling Using Digital Waveguides"、
McIntyre, Schumacher & Woodhouse (1983) の非線形励振の枠組み、
Adrien (1991) のモーダル合成。パラメータは自前で較正した近似値で、
実楽器の実測ではない。
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

import numpy as np
from numba import njit
from scipy.signal import butter, sosfilt

from .audio import SAMPLE_RATE, midi_to_freq
from .modal import modal_synthesis

CORE_REED, CORE_LIP, CORE_JET = 0, 1, 2


@dataclass(frozen=True)
class InstrumentSpec:
    key: str
    name_ja: str
    core: str  # "reed" / "lip" / "jet" / "percussion"
    midi_low: int
    midi_high: int
    # 導波管パラメータ
    loop_a: float = 0.35        # ループ内低域通過の係数（大きいほど明るい）
    loop_a_slope: float = 0.1   # 息圧で明るくなる度合い
    stiffness: float = 0.7      # リードの硬さ
    exc_mix: float = 0.35       # 励振信号の混ぜ量
    reflection: float = -0.92   # 管端の反射係数
    dp_scale: float = 0.7       # 管内圧が励振に効く強さ
    breath_pp: float = 0.1      # ppでの息圧
    breath_ff: float = 0.24     # ffでの息圧
    noise_gain: float = 0.012   # 息の雑音
    radiation_hz: float = 6000.0  # 放射の低域通過（ベルの効き）
    formant_hz: float = 0.0     # フォルマント強調の中心（0で無効）
    formant_db: float = 0.0
    # 演奏と合奏の既定値
    vibrato_cents: float = 0.0
    vibrato_rate: float = 5.0
    attack_seconds: float = 0.05
    # 発音開始から音の芯が立つまでの遅れ。合奏描画で開始時刻を
    # 前倒ししてアタックを揃えるための補償量（実測t50に基づく近似）。
    onset_seconds: float = 0.012
    gain: float = 0.85
    players: int = 1
    pan: float = 0.0            # -1..1
    row: int = 1                # 前列0、後列ほど大きい（残響と遅延に使う）
    # 打楽器用
    perc_kind: str = ""
    # ギター用（core="guitar"）: "acoustic" / "electric"
    guitar_kind: str = ""
    saturation: float = 1.0     # ループ内飽和の強さ。ジェットは弱める（音高がずれるため）
    delay_scale: float = 1.0    # 較正による遅延の倍率補正
    delay_offset: float = 0.0   # 較正による遅延のサンプル単位補正


def _spec(key, name_ja, core, low, high, **kw):
    return InstrumentSpec(key, name_ja, core, low, high, **kw)


INSTRUMENTS: dict[str, InstrumentSpec] = {spec.key: spec for spec in [
    _spec("piccolo", "ピッコロ", "jet", 74, 102, loop_a=0.38, loop_a_slope=0.08,
          exc_mix=0.4, breath_pp=0.18, breath_ff=0.45, noise_gain=0.018, saturation=0.4, delay_scale=1.03, delay_offset=-0.6,
          radiation_hz=9000, vibrato_cents=15, gain=0.45, players=1,
          pan=-0.3, row=0),
    _spec("flute", "フルート", "jet", 60, 96, loop_a=0.3, loop_a_slope=0.08,
          exc_mix=0.4, breath_pp=0.2, breath_ff=0.5, noise_gain=0.024, saturation=0.4, delay_scale=1.03, delay_offset=-0.9,
          radiation_hz=7500, vibrato_cents=18, gain=0.75, players=6,
          pan=-0.25, row=0),
    _spec("oboe", "オーボエ", "reed", 58, 91, loop_a=0.45, loop_a_slope=0.12,
          stiffness=1.2, exc_mix=0.45, reflection=-0.88, dp_scale=0.8,
          breath_pp=0.08, breath_ff=0.2, radiation_hz=5200,
          formant_hz=1200, formant_db=2.5, vibrato_cents=12, noise_gain=0.007, gain=0.85,
          players=2, pan=-0.1, row=0),
    _spec("bassoon", "ファゴット", "reed", 34, 75, loop_a=0.4, loop_a_slope=0.1,
          stiffness=1.0, exc_mix=0.45, reflection=-0.9, dp_scale=0.8,
          breath_pp=0.08, breath_ff=0.2, radiation_hz=3600,
          formant_hz=500, formant_db=3.5, vibrato_cents=10, onset_seconds=0.02, noise_gain=0.007, gain=0.85,
          players=2, pan=0.15, row=1),
    _spec("clarinet", "クラリネット", "reed", 50, 94, loop_a=0.35,
          loop_a_slope=0.1, stiffness=0.7, exc_mix=0.35,
          breath_pp=0.09, breath_ff=0.24, radiation_hz=4800,
          noise_gain=0.007, gain=0.8, players=8, pan=-0.05, row=0),
    _spec("bass_clarinet", "バスクラリネット", "reed", 38, 82, loop_a=0.28,
          loop_a_slope=0.08, stiffness=0.65, exc_mix=0.35,
          breath_pp=0.09, breath_ff=0.24, radiation_hz=3600,
          onset_seconds=0.016, noise_gain=0.007, gain=0.85, players=1, pan=0.1, row=1),
    _spec("soprano_sax", "ソプラノサックス", "reed", 56, 88, loop_a=0.48,
          loop_a_slope=0.25, stiffness=0.55, exc_mix=0.42, reflection=-0.9,
          breath_pp=0.09, breath_ff=0.26, radiation_hz=5600,
          noise_gain=0.006, formant_hz=900, formant_db=2.5, vibrato_cents=18, gain=0.9,
          players=1, pan=0.25, row=1),
    _spec("alto_sax", "アルトサックス", "reed", 49, 82, loop_a=0.45,
          loop_a_slope=0.28, stiffness=0.55, exc_mix=0.42, reflection=-0.9,
          breath_pp=0.09, breath_ff=0.26, radiation_hz=5200,
          noise_gain=0.006, formant_hz=800, formant_db=2.5, vibrato_cents=20, gain=0.9,
          players=3, pan=0.25, row=1),
    _spec("tenor_sax", "テナーサックス", "reed", 44, 77, loop_a=0.42,
          loop_a_slope=0.25, stiffness=0.55, exc_mix=0.42, reflection=-0.9,
          breath_pp=0.09, breath_ff=0.26, radiation_hz=4600,
          noise_gain=0.006, formant_hz=650, formant_db=2.5, vibrato_cents=18, onset_seconds=0.014, gain=0.9,
          players=2, pan=0.3, row=1),
    _spec("baritone_sax", "バリトンサックス", "reed", 37, 70, loop_a=0.38,
          loop_a_slope=0.22, stiffness=0.5, exc_mix=0.42, reflection=-0.9,
          breath_pp=0.09, breath_ff=0.26, radiation_hz=4000,
          noise_gain=0.006, formant_hz=500, formant_db=2.5, vibrato_cents=14, onset_seconds=0.02, gain=0.95,
          players=1, pan=0.35, row=1),
    _spec("trumpet", "トランペット", "lip", 54, 84, loop_a=0.22,
          loop_a_slope=0.55, exc_mix=0.55, dp_scale=1.1,
          breath_pp=0.18, breath_ff=0.75, radiation_hz=7000,
          vibrato_cents=10, attack_seconds=0.035, gain=1.0, players=6,
          pan=0.1, row=2),
    _spec("horn", "ホルン", "lip", 41, 77, loop_a=0.16, loop_a_slope=0.35,
          exc_mix=0.5, reflection=-0.93, dp_scale=1.1,
          breath_pp=0.18, breath_ff=0.7, radiation_hz=4200,
          vibrato_cents=8, attack_seconds=0.06, onset_seconds=0.02, gain=0.85, players=4,
          pan=-0.2, row=2),
    _spec("trombone", "トロンボーン", "lip", 40, 72, loop_a=0.18,
          loop_a_slope=0.45, exc_mix=0.55, dp_scale=1.1,
          breath_pp=0.18, breath_ff=0.75, radiation_hz=5600,
          vibrato_cents=8, attack_seconds=0.045, onset_seconds=0.016, gain=0.95, players=4,
          pan=0.2, row=2),
    _spec("euphonium", "ユーフォニアム", "lip", 41, 72, loop_a=0.14,
          loop_a_slope=0.32, exc_mix=0.5, reflection=-0.93, dp_scale=1.1,
          breath_pp=0.18, breath_ff=0.7, radiation_hz=4000,
          vibrato_cents=14, attack_seconds=0.055, onset_seconds=0.02, gain=0.9, players=2,
          pan=0.15, row=2),
    _spec("tuba", "チューバ", "lip", 26, 58, loop_a=0.12, loop_a_slope=0.25,
          exc_mix=0.5, reflection=-0.94, dp_scale=1.1,
          breath_pp=0.18, breath_ff=0.7, radiation_hz=3000,
          attack_seconds=0.07, onset_seconds=0.035, gain=1.0, players=3, pan=0.0, row=3),
    # 打楽器
    _spec("timpani", "ティンパニ", "percussion", 38, 62, gain=1.0, players=1,
          pan=-0.15, row=3, perc_kind="timpani"),
    _spec("snare_drum", "スネアドラム", "percussion", 0, 127, gain=1.1,
          players=1, pan=0.1, row=3, perc_kind="snare"),
    _spec("bass_drum", "バスドラム", "percussion", 0, 127, gain=1.0,
          players=1, pan=0.0, row=3, perc_kind="bass_drum"),
    _spec("cymbals", "シンバル", "percussion", 0, 127, gain=0.7, players=1,
          pan=0.2, row=3, perc_kind="cymbals"),
    _spec("glockenspiel", "グロッケンシュピール", "percussion", 79, 108,
          gain=0.55, players=1, pan=0.3, row=3, perc_kind="glockenspiel"),
    _spec("xylophone", "シロフォン", "percussion", 65, 96, gain=0.7,
          players=1, pan=0.3, row=3, perc_kind="xylophone"),
    _spec("marimba", "マリンバ", "percussion", 45, 96, gain=0.8, players=1,
          pan=0.3, row=3, perc_kind="marimba"),
    _spec("vibraphone", "ヴィブラフォン", "percussion", 53, 89, gain=0.7,
          players=1, pan=0.3, row=3, perc_kind="vibraphone"),
    _spec("chimes", "チューブラーベル", "percussion", 60, 84, gain=0.8,
          players=1, pan=0.35, row=3, perc_kind="chimes"),
    _spec("triangle", "トライアングル", "percussion", 0, 127, gain=0.5,
          players=1, pan=0.35, row=3, perc_kind="triangle"),
    _spec("tambourine", "タンバリン", "percussion", 0, 127, gain=0.6,
          players=1, pan=0.3, row=3, perc_kind="tambourine"),
    _spec("hi_hat", "ハイハット", "percussion", 0, 127, gain=0.75,
          players=1, pan=-0.25, row=3, perc_kind="hi_hat"),
    _spec("ride_cymbal", "ライドシンバル", "percussion", 0, 127, gain=0.6,
          players=1, pan=0.25, row=3, perc_kind="ride"),
    # ギター（Karplus-Strong撥弦。胴共鳴とピックアップ／アンプで分ける）
    _spec("acoustic_guitar", "アコースティックギター", "guitar", 40, 84,
          gain=0.9, players=1, pan=-0.15, row=1, onset_seconds=0.004,
          guitar_kind="acoustic"),
    _spec("electric_guitar", "エレキギター", "guitar", 40, 88,
          gain=1.0, players=1, pan=0.2, row=1, onset_seconds=0.004,
          guitar_kind="electric"),
]}


@njit(cache=True, fastmath=True)
def _sustained_kernel(delay_curve, a_curve, breath_curve, core, stiffness,
                      exc_mix, reflection, dp_scale, noise_gain, saturation, seed):
    rng_state = np.int64(seed) | np.int64(1)
    count = delay_curve.shape[0]
    hist = np.zeros(count)
    lowpass = 0.0
    dc = 0.0
    for n in range(count):
        delay = delay_curve[n]
        pos = n - delay
        index = int(np.floor(pos))
        frac = pos - index
        delayed = 0.0
        if index >= 0:
            delayed = hist[index] * (1.0 - frac)
            if index + 1 < count:
                delayed += hist[index + 1] * frac
        a = a_curve[n]
        lowpass += a * (delayed - lowpass)
        breath = breath_curve[n]
        # 息の雑音用の軽い乱数（線形合同法）。np.randomは描画の律速になる
        rng_state = (rng_state * np.int64(1103515245) + np.int64(12345)) & np.int64(0x7FFFFFFF)
        noise = (rng_state / 1073741824.0 - 1.0) * noise_gain
        if core == 0:  # reed
            dp = breath + noise - dp_scale * lowpass
            opening = 1.0 - stiffness * dp
            if opening < 0.0:
                opening = 0.0
            elif opening > 1.2:
                opening = 1.2
            exc = opening * (1.0 if dp >= 0.0 else -1.0) * np.sqrt(abs(dp) + 1e-9)
        elif core == 1:  # lip
            dp = breath + noise - dp_scale * lowpass
            opening = 0.5 + 0.5 * np.tanh(3.0 * dp)
            exc = opening * np.tanh(2.0 * dp)
        else:  # jet
            jet_pos = n - delay * 0.8
            jet_index = int(np.floor(jet_pos))
            jet_frac = jet_pos - jet_index
            jet_delayed = 0.0
            if jet_index >= 0:
                jet_delayed = hist[jet_index] * (1.0 - jet_frac)
                if jet_index + 1 < count:
                    jet_delayed += hist[jet_index + 1] * jet_frac
            exc = np.tanh(2.0 * (breath + noise * 2.0 - 1.2 * jet_delayed))
        dc += 0.001 * (exc - dc)
        value = reflection * lowpass + exc_mix * (exc - dc)
        hist[n] = np.tanh(saturation * value) / np.tanh(saturation)
    return hist


@lru_cache(maxsize=None)
def _lowpass_sos(cutoff: float, sample_rate: int):
    return butter(4, cutoff, btype="low", fs=sample_rate, output="sos")


@lru_cache(maxsize=None)
def _peaking_sos(freq: float, gain_db: float, sample_rate: int, q: float = 1.0):
    """RBJのピーキングフィルタ。フォルマント強調用。"""
    amp = 10.0 ** (gain_db / 40.0)
    omega = 2.0 * np.pi * freq / sample_rate
    alpha = np.sin(omega) / (2.0 * q)
    b = np.array([1 + alpha * amp, -2 * np.cos(omega), 1 - alpha * amp])
    a = np.array([1 + alpha / amp, -2 * np.cos(omega), 1 - alpha / amp])
    return np.array([[b[0] / a[0], b[1] / a[0], b[2] / a[0],
                      1.0, a[1] / a[0], a[2] / a[0]]])


def breath_for_dynamic(spec: InstrumentSpec, dynamic: float) -> float:
    """強弱レベル0..1を息圧へ。pp側を少し圧縮する。"""
    ratio = np.clip(dynamic, 0.0, 1.0) ** 0.8
    return spec.breath_pp + (spec.breath_ff - spec.breath_pp) * ratio


def render_sustained(spec: InstrumentSpec, freq_curve: np.ndarray,
                     breath_curve: np.ndarray, sample_rate: int = SAMPLE_RATE,
                     seed: int = 1, mute: bool = False,
                     noise_scale: float = 1.0,
                     brightness: float = 0.5) -> np.ndarray:
    """音高曲線と息圧曲線（サンプル単位）から持続音を描画する。

    brightnessは0..1で、強いほど放射フィルタを開いて明るくする。
    noise_scaleは息の雑音の倍率（奏者ごとのばらつき用）。
    """
    freq_curve = np.asarray(freq_curve, dtype=np.float64)
    breath_curve = np.asarray(breath_curve, dtype=np.float64)
    a_curve = np.clip(spec.loop_a + spec.loop_a_slope * breath_curve, 0.03, 0.85)
    # ループ内低域通過の位相遅れを補償して調律する。
    # ジェット駆動は励振側の位相が違うため補償を弱める（較正で決めた係数）。
    omega = 2.0 * np.pi * freq_curve / sample_rate
    phase_delay = np.arctan2((1 - a_curve) * np.sin(omega),
                             1 - (1 - a_curve) * np.cos(omega)) / omega
    compensation = 0.0 if spec.core == "jet" else 1.0
    delay_curve = sample_rate / (2.0 * freq_curve) - compensation * phase_delay
    delay_curve = np.maximum(delay_curve * spec.delay_scale + spec.delay_offset, 2.0)
    core = {"reed": CORE_REED, "lip": CORE_LIP, "jet": CORE_JET}[spec.core]
    signal = _sustained_kernel(
        delay_curve, a_curve, breath_curve, core, spec.stiffness,
        spec.exc_mix, spec.reflection, spec.dp_scale,
        spec.noise_gain * noise_scale, spec.saturation, seed)
    # 放射: ベルや音孔からの出方を低域通過で近似する。
    # 強く吹くほどベルが開いて明るくなる分を、遮断周波数で近似する。
    cutoff = min(spec.radiation_hz * 0.75 * (0.78 + 0.5 * brightness),
                 sample_rate * 0.45)
    if mute:
        cutoff = min(cutoff, 1400.0)
    signal = sosfilt(_lowpass_sos(round(cutoff, 1), sample_rate), signal)
    if spec.formant_hz and not mute:
        signal = sosfilt(_peaking_sos(spec.formant_hz, spec.formant_db, sample_rate),
                         signal)
    if mute:
        signal = signal * 0.55
    return signal


def _noise_burst(duration: float, sample_rate: int, seed: int,
                 decay_seconds: float) -> np.ndarray:
    rng = np.random.default_rng(seed)
    count = int(duration * sample_rate)
    t = np.arange(count) / sample_rate
    return rng.standard_normal(count) * np.exp(-t / max(decay_seconds, 1e-4))


def render_percussion(spec: InstrumentSpec, midi: int, duration: float,
                      velocity: float, sample_rate: int = SAMPLE_RATE,
                      seed: int = 1) -> np.ndarray:
    """打楽器1打。モーダル合成と雑音の混合。velocityは0..1。"""
    kind = spec.perc_kind
    freq = midi_to_freq(midi)
    count = int(duration * sample_rate)
    signal = np.zeros(count)
    if kind == "timpani":
        signal += modal_synthesis(freq, duration, sample_rate, model="membrane",
                                  t60=2.8, damping_exponent=0.5)
        signal += 0.25 * _noise_burst(duration, sample_rate, seed, 0.03)
    elif kind == "snare":
        tone = modal_synthesis(185.0, min(duration, 0.4), sample_rate,
                               model="membrane", t60=0.18)
        signal[:tone.size] += 0.7 * tone[:count]
        noise = _noise_burst(duration, sample_rate, seed, 0.09)
        sos = butter(2, [1400, 9000], btype="band", fs=sample_rate, output="sos")
        signal += 0.9 * sosfilt(sos, noise)
    elif kind == "bass_drum":
        signal += modal_synthesis(55.0, duration, sample_rate, model="membrane",
                                  t60=0.9, damping_exponent=0.6)
        noise = _noise_burst(duration, sample_rate, seed, 0.05)
        sos = butter(2, 400, btype="low", fs=sample_rate, output="sos")
        signal += 0.6 * sosfilt(sos, noise)
    elif kind == "cymbals":
        # シンバルはモーダル＋雑音の混合（承認済みの切り捨て条件）
        signal += 0.5 * modal_synthesis(320.0, duration, sample_rate,
                                        model="plate", t60=3.5,
                                        damping_exponent=0.35)
        noise = _noise_burst(duration, sample_rate, seed, 1.4)
        sos = butter(2, 5500, btype="high", fs=sample_rate, output="sos")
        signal += 0.8 * sosfilt(sos, noise)
    elif kind in ("glockenspiel", "xylophone", "marimba", "vibraphone",
                  "triangle", "chimes"):
        model = "bell" if kind == "chimes" else "bar"
        t60 = {"glockenspiel": 2.5, "xylophone": 0.5, "marimba": 1.3,
               "vibraphone": 3.0, "triangle": 4.0, "chimes": 4.0}[kind]
        base = 6200.0 if kind == "triangle" else freq
        tone = modal_synthesis(base, duration, sample_rate, model=model, t60=t60,
                               damping_exponent=0.8)
        if kind == "vibraphone":
            t = np.arange(count) / sample_rate
            tone = tone * (0.75 + 0.25 * np.sin(2 * np.pi * 4.5 * t))
        if kind == "marimba":
            sos = butter(2, 3500, btype="low", fs=sample_rate, output="sos")
            tone = sosfilt(sos, tone)
        signal += tone
        signal += 0.15 * _noise_burst(duration, sample_rate, seed, 0.01)
    elif kind == "hi_hat":
        # 閉じたハイハット: 高域雑音の短い打撃＋金属モード
        noise = _noise_burst(duration, sample_rate, seed, 0.045)
        sos = butter(2, 7500, btype="high", fs=sample_rate, output="sos")
        signal += 0.85 * sosfilt(sos, noise)
        tone = modal_synthesis(8400.0, min(duration, 0.3),
                               sample_rate, model="bar", t60=0.25)
        signal[:tone.size] += 0.25 * tone[:count]
    elif kind == "ride":
        # ライド: ピング（棒モード）とウォッシュ（雑音）
        signal += 0.45 * modal_synthesis(4200.0, duration, sample_rate,
                                          model="bar", t60=1.6,
                                          damping_exponent=0.5)
        noise = _noise_burst(duration, sample_rate, seed, 0.7)
        sos = butter(2, 6000, btype="high", fs=sample_rate, output="sos")
        signal += 0.45 * sosfilt(sos, noise)
    elif kind == "tambourine":
        noise = _noise_burst(duration, sample_rate, seed, 0.25)
        sos = butter(2, 6500, btype="high", fs=sample_rate, output="sos")
        signal += 0.7 * sosfilt(sos, noise)
        signal += 0.3 * modal_synthesis(7200.0, duration, sample_rate,
                                        model="bar", t60=0.8)
    else:
        raise ValueError(f"unknown percussion kind: {kind}")
    # 強打ほど明るくする簡易な速度感度
    return signal[:count] * (0.25 + 0.75 * velocity)


@njit(cache=True, fastmath=True)
def _guitar_kernel(count, period, delay, a, gain, pick_position,
                   noise_mix, seed):
    """Karplus-Strong撥弦のnumba版。初期変位は三角形＋ピックの雑音。"""
    rng_state = np.int64(seed) | np.int64(1)
    hist = np.zeros(count)
    first = int(np.ceil(period))
    if first > count:
        first = count
    for n in range(first):
        phase = n / period
        if phase < pick_position:
            value = phase / pick_position
        else:
            value = (1.0 - phase) / (1.0 - pick_position)
        rng_state = (rng_state * np.int64(1103515245) + np.int64(12345)) \
            & np.int64(0x7FFFFFFF)
        noise = rng_state / 1073741824.0 - 1.0
        hist[n] = (value - 0.5) + noise_mix * noise * (1.0 - phase)
    lowpass = 0.0
    for n in range(first, count):
        pos = n - delay
        index = int(np.floor(pos))
        frac = pos - index
        delayed = 0.0
        if index >= 0:
            delayed = hist[index] * (1.0 - frac)
            if index + 1 < count:
                delayed += hist[index + 1] * frac
        lowpass += a * (delayed - lowpass)
        hist[n] = gain * lowpass
    return hist


def render_guitar(spec: InstrumentSpec, midi: int, duration: float,
                  velocity: float = 0.7, sample_rate: int = SAMPLE_RATE,
                  seed: int = 1, mute: bool = False,
                  palm_mute: bool = False) -> np.ndarray:
    """ギター1音。アコースティックは胴の共鳴、エレキはピックアップ位置の
    フィルタとアンプ的な飽和で分ける。muteは短く切るカッティング用、
    palm_muteは手のひらで押さえた鈍い音。
    """
    kind = spec.guitar_kind or "acoustic"
    freq = midi_to_freq(midi)
    velocity = float(np.clip(velocity, 0.05, 1.0))
    if mute:
        t60, brightness = 0.28, 0.35
    elif palm_mute:
        t60, brightness = 0.55, 0.3
    elif kind == "electric":
        t60, brightness = 3.6, 0.45 + 0.4 * velocity
    else:
        t60, brightness = 2.8, 0.4 + 0.35 * velocity
    pick_position = 0.12 if kind == "electric" else 0.18
    a = 0.08 + 0.84 * brightness ** 2
    period = sample_rate / freq
    delay = max(2.0, period - (1.0 - a) / a)
    gain = 10.0 ** (-3.0 / (freq * t60))
    count = int(duration * sample_rate)
    signal = _guitar_kernel(count, period, delay, a, gain, pick_position,
                            0.25, seed)
    if kind == "acoustic":
        # 胴の共鳴（低域の膨らみ）と、木の胴らしい高域の落ち
        signal = sosfilt(_peaking_sos(105.0, 4.0, sample_rate), signal)
        signal = sosfilt(_peaking_sos(230.0, 2.5, sample_rate), signal)
        cutoff = 1800.0 if (mute or palm_mute) else 6800.0
        signal = sosfilt(_lowpass_sos(cutoff, sample_rate), signal)
    else:
        # ピックアップの明るさと、アンプの飽和（強く弾くほど歪む）
        signal = sosfilt(_peaking_sos(2800.0, 3.0, sample_rate), signal)
        drive = 1.1 + 2.4 * velocity
        signal = np.tanh(drive * signal) / np.tanh(drive * 0.6)
        cutoff = 1600.0 if (mute or palm_mute) else 5200.0
        signal = sosfilt(_lowpass_sos(cutoff, sample_rate), signal)
    return signal * (0.3 + 0.7 * velocity)


def render_guitar_chord(spec: InstrumentSpec, midis: list[int],
                        duration: float, velocity: float = 0.7,
                        sample_rate: int = SAMPLE_RATE, seed: int = 1,
                        strum_seconds: float = 0.012,
                        upstroke: bool = False, mute: bool = False,
                        palm_mute: bool = False) -> np.ndarray:
    """コード弾き。弦ごとに時間差を付けてストロークにする。"""
    total = int((duration + strum_seconds * max(len(midis) - 1, 0))
                * sample_rate)
    signal = np.zeros(total)
    order = list(reversed(range(len(midis)))) if upstroke \
        else list(range(len(midis)))
    for position, index in enumerate(order):
        one = render_guitar(spec, midis[index], duration, velocity,
                            sample_rate, seed=seed + index, mute=mute,
                            palm_mute=palm_mute)
        start = int(position * strum_seconds * sample_rate)
        end = min(total, start + one.size)
        signal[start:end] += one[:end - start] / np.sqrt(len(midis))
    return signal


def calibrate(spec: InstrumentSpec, midis: list[int],
              dynamics: list[float], sample_rate: int = SAMPLE_RATE,
              duration: float = 1.0) -> list[dict]:
    """音高×強弱の較正表を作る。音高誤差・RMS・明るさを測る。"""
    from .analysis import cents_error, peak_frequency, spectral_centroid

    rows = []
    count = int(duration * sample_rate)
    t = np.arange(count) / sample_rate
    envelope = np.minimum(1.0, t / 0.06) * np.minimum(
        1.0, np.maximum(0.0, (duration - t) / 0.12))
    for midi in midis:
        for dynamic in dynamics:
            freq = midi_to_freq(midi)
            breath = breath_for_dynamic(spec, dynamic) * envelope
            signal = render_sustained(spec, np.full(count, freq), breath,
                                      sample_rate, seed=7)
            segment = signal[count // 2: int(count * 0.9)]
            measured = peak_frequency(segment, sample_rate)
            rows.append({
                "instrument": spec.key,
                "midi": midi,
                "dynamic": dynamic,
                "cents_error": cents_error(measured, freq) if measured > 0 else None,
                "rms": float(np.sqrt(np.mean(segment ** 2))),
                "centroid_ratio": float(spectral_centroid(segment, sample_rate) / freq),
            })
    return rows
