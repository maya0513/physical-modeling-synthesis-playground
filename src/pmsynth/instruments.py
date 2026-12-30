"""吹奏楽の楽器の芯。

管楽器は、息の流れをリード・唇・空気の噴流が震えに変え、
管の中を行き来する波がその震えを育て、ベルや音孔から音が出る。
ここではその流れを、音の高さと息の強さの曲線を受け取る形で描く。

楽器ごとの違いは、管がまっすぐか先広がりか、ベルの開き方、
音孔から音が漏れ始める高さ、よく鳴る高さの集まり（声の個性に
当たるもの）で付ける。強く吹くほど明るくなること、音域によって
音色が変わることも入れる。

出典:
- McIntyre, Schumacher & Woodhouse (1983) "On the oscillations of
  musical instruments"（リード・唇・噴流の震え方）
- Smith (1992) "Physical Modeling Using Digital Waveguides"
- Fletcher & Rossing (1998) "The Physics of Musical Instruments"
  （管の形、ベルからの出方、音孔）

数値は文献の傾向をもとに自前で較正した近似で、実機の実測ではない。
打楽器は percussion.py、ギターは guitar.py にある。
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

import numpy as np
from numba import njit
from scipy.signal import butter, sosfilt

from .audio import SAMPLE_RATE, midi_to_freq
from .guitar import render_guitar, render_guitar_chord  # noqa: F401
from .percussion import render_percussion  # noqa: F401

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
    bore: str = "full"          # "closed"は片側が閉じた円筒管（クラリネット）、他は全倍音型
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
    _spec("clarinet", "クラリネット", "reed", 50, 94, bore="closed", loop_a=0.35,
          loop_a_slope=0.1, stiffness=0.7, exc_mix=0.35,
          breath_pp=0.09, breath_ff=0.24, radiation_hz=4800,
          noise_gain=0.007, gain=0.8, players=8, pan=-0.05, row=0),
    _spec("bass_clarinet", "バスクラリネット", "reed", 38, 82, bore="closed", loop_a=0.28,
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
          vibrato_cents=10, attack_seconds=0.035, gain=0.82, players=6,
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
    # ギター（弦・胴・ピックアップ／アンプのモデルは guitar.py）
    _spec("acoustic_guitar", "アコースティックギター", "guitar", 40, 84,
          gain=0.9, players=1, pan=-0.15, row=1, onset_seconds=0.004,
          guitar_kind="acoustic"),
    _spec("electric_guitar", "エレキギター", "guitar", 40, 88,
          gain=1.0, players=1, pan=0.2, row=1, onset_seconds=0.004,
          guitar_kind="electric"),
]}


@njit(cache=True, fastmath=True)
def _sustained_kernel(delay_curve, a_curve, breath_curve, core, stiffness,
                      exc_mix_curve, reflection_curve, steep_curve,
                      dp_scale, noise_gain, saturation, state_coeff, seed,
                      jet_delay_curve, even_curve, asym_curve):
    """管の中を行き来する波と、入口の震えを描く。

    リードや唇には重さがあるため、開き方は一瞬では変わらない。
    その遅れを state_coeff で表す。強い音では管の中の波の形が
    少し崩れて高い成分が増える分を steep_curve で表す。
    """
    rng_state = np.int64(seed) | np.int64(1)
    count = delay_curve.shape[0]
    hist = np.zeros(count)
    lowpass = 0.0
    lowpass2 = 0.0
    full_lowpass = 0.0
    full_lowpass2 = 0.0
    dc = 0.0
    opening_state = 0.5
    exc_state = 0.0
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
        # 管の壁での損失は、1段ではなく2段でなだらかに効く
        lowpass += a * (delayed - lowpass)
        lowpass2 += a * (lowpass - lowpass2)
        bore = 0.72 * lowpass + 0.28 * lowpass2
        # 1周期遅れて戻る波。円錐管・両端の開いた管・金管では
        # 偶数倍音も管に残るため、この戻りが要る。片側が閉じた
        # 円筒管のクラリネットでは弱くする。
        full_pos = n - 2.0 * delay
        full_index = int(np.floor(full_pos))
        full_frac = full_pos - full_index
        full_delayed = 0.0
        if full_index >= 0:
            full_delayed = hist[full_index] * (1.0 - full_frac)
            if full_index + 1 < count:
                full_delayed += hist[full_index + 1] * full_frac
        full_lowpass += a * (full_delayed - full_lowpass)
        full_lowpass2 += a * (full_lowpass - full_lowpass2)
        bore_full = 0.72 * full_lowpass + 0.28 * full_lowpass2
        breath = breath_curve[n]
        rng_state = (rng_state * np.int64(1103515245) + np.int64(12345)) & np.int64(0x7FFFFFFF)
        noise = (rng_state / 1073741824.0 - 1.0) * noise_gain
        if core == 0:  # リード
            dp = breath + noise - dp_scale * bore
            target = 1.0 - stiffness * dp
            if target < 0.0:
                target = 0.0
            elif target > 1.2:
                target = 1.2
            opening_state += state_coeff * (target - opening_state)
            exc = opening_state * (1.0 if dp >= 0.0 else -1.0) \
                * np.sqrt(abs(dp) + 1e-9)
        elif core == 1:  # 唇
            dp = breath + noise - dp_scale * bore
            target = 0.5 + 0.5 * np.tanh(3.0 * dp)
            opening_state += state_coeff * (target - opening_state)
            exc = opening_state * np.tanh(2.0 * dp)
        else:  # 空気の噴流
            jet_pos = n - jet_delay_curve[n]
            jet_index = int(np.floor(jet_pos))
            jet_frac = jet_pos - jet_index
            jet_delayed = 0.0
            if jet_index >= 0:
                jet_delayed = hist[jet_index] * (1.0 - jet_frac)
                if jet_index + 1 < count:
                    jet_delayed += hist[jet_index + 1] * jet_frac
            target = np.tanh(2.0 * (breath + noise * 2.0
                                     - 1.2 * jet_delayed))
            exc_state += state_coeff * (target - exc_state)
            exc = exc_state
        dc += 0.001 * (exc - dc)
        value = reflection_curve[n] * bore + even_curve[n] * bore_full \
            + asym_curve[n] * (bore * bore - 0.25) \
            + exc_mix_curve[n] * (exc - dc)
        # 強い音で波の形が崩れ、高い成分が増える
        value = value + steep_curve[n] * value * abs(value)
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


# 楽器ごとの管とベルの性格。
# cutoff: 音孔から音が漏れ始める高さの目安。これより高い成分は
#   管の中に戻りにくく、音の芯が少し弱まる。
# radiation: ベルから音が出るときの明るさの付き方。
# formants: よく鳴る高さと、へこむ高さ（声の個性に当たるもの）。
# brightness_slope: 強く吹いたときの明るさの増え方。
_WIND_CHARACTER = {
    "piccolo": dict(cutoff=2600, radiation=0.55, brightness_slope=0.110,
                    formants=[(3200, 2.0), (5200, 1.5)]),
    "flute": dict(cutoff=2200, radiation=0.42, brightness_slope=0.121,
                  formants=[(2400, 1.6), (4200, 1.2), (900, -1.0)]),
    "oboe": dict(cutoff=1500, radiation=0.30, brightness_slope=0.165,
                 formants=[(1150, 4.0), (2300, 2.6), (3400, -2.0),
                           (4600, 1.6)]),
    "bassoon": dict(cutoff=1100, radiation=0.24, brightness_slope=0.154,
                    formants=[(480, 4.2), (950, 2.4), (1700, -2.4),
                              (2600, 1.8)]),
    "clarinet": dict(cutoff=1500, radiation=0.26, brightness_slope=0.187,
                     formants=[(1500, 2.2), (2800, -1.6), (3600, 1.4)]),
    "bass_clarinet": dict(cutoff=1200, radiation=0.22, brightness_slope=0.165,
                          formants=[(900, 2.4), (2100, -1.4), (3000, 1.2)]),
    "soprano_sax": dict(cutoff=1600, radiation=0.38, brightness_slope=0.231,
                        formants=[(900, 3.0), (2100, 2.2), (3300, -1.6)]),
    "alto_sax": dict(cutoff=1400, radiation=0.36, brightness_slope=0.253,
                     formants=[(780, 3.2), (1850, 2.4), (3000, -1.8),
                               (4200, 1.4)]),
    "tenor_sax": dict(cutoff=1250, radiation=0.34, brightness_slope=0.242,
                      formants=[(650, 3.2), (1550, 2.4), (2600, -1.8)]),
    "baritone_sax": dict(cutoff=1050, radiation=0.30, brightness_slope=0.220,
                         formants=[(500, 3.4), (1250, 2.4), (2200, -1.6)]),
    "trumpet": dict(cutoff=99999, radiation=0.62, brightness_slope=0.341,
                    formants=[(1200, 2.0), (2600, 2.8), (4200, 1.8)]),
    "horn": dict(cutoff=99999, radiation=0.30, brightness_slope=0.231,
                 formants=[(700, 2.6), (1500, -1.8), (2400, 1.2)]),
    "trombone": dict(cutoff=99999, radiation=0.52, brightness_slope=0.308,
                     formants=[(900, 2.2), (2100, 2.6), (3600, 1.6)]),
    "euphonium": dict(cutoff=99999, radiation=0.34, brightness_slope=0.220,
                      formants=[(650, 2.8), (1400, -1.4), (2300, 1.4)]),
    "tuba": dict(cutoff=99999, radiation=0.28, brightness_slope=0.198,
                 formants=[(420, 3.0), (950, 1.8), (1800, -1.2)]),
}


def render_sustained(spec: InstrumentSpec, freq_curve: np.ndarray,
                     breath_curve: np.ndarray, sample_rate: int = SAMPLE_RATE,
                     seed: int = 1, mute: bool = False,
                     noise_scale: float = 1.0,
                     brightness=0.5) -> np.ndarray:
    """音の高さと息の強さの曲線から、管楽器の音を描く。

    brightnessは強弱に当たる0..1の値か曲線で、強いほど明るくなる。
    noise_scaleは息の雑音の倍率（奏者ごとのばらつき用）。
    """
    freq_curve = np.asarray(freq_curve, dtype=np.float64)
    breath_curve = np.asarray(breath_curve, dtype=np.float64)
    count = freq_curve.size
    bright = np.broadcast_to(
        np.asarray(brightness, dtype=np.float64), (count,)).copy()
    bright = np.clip(bright, 0.0, 1.0)
    character = _WIND_CHARACTER.get(spec.key, {})
    slope = character.get("brightness_slope", spec.loop_a_slope)
    # 音域の位置。低い音域と高い音域で音色が変わる分に使う。
    median_freq = float(np.median(freq_curve)) if count else 440.0
    low_freq = midi_to_freq(spec.midi_low)
    high_freq = midi_to_freq(spec.midi_high)
    register = np.clip(np.log2(max(median_freq, 1.0) / low_freq)
                       / max(np.log2(high_freq / low_freq), 0.1), 0.0, 1.0)
    a_curve = np.clip(
        spec.loop_a + slope * (bright - 0.35)
        + 0.05 * (register - 0.5), 0.04, 0.88)
    # 管の壁での損失の位相遅れを補償して調律する。
    omega = 2.0 * np.pi * freq_curve / sample_rate
    phase_delay = np.arctan2((1 - a_curve) * np.sin(omega),
                             1 - (1 - a_curve) * np.cos(omega)) / omega
    compensation = 0.0 if spec.core == "jet" else 1.0
    # 半周期で反転して戻る波と、1周期で戻る波を分けて持つ。
    # 前者だけだと全楽器が奇数倍音中心のクラリネット型になる。
    delay_curve = sample_rate / (2.0 * freq_curve) \
        - compensation * phase_delay
    delay_curve = delay_curve * spec.delay_scale + spec.delay_offset
    # 入口の震えの遅れで音程が下がる分を、系統と強弱で補正する
    if spec.core == "jet":
        delay_curve = delay_curve * (0.962 + 0.014 * bright)
    elif spec.core == "lip":
        delay_curve = delay_curve * (1.008 - 0.010 * (1.0 - bright)
                                     - 0.006 * register)
    delay_curve = np.maximum(delay_curve, 2.0)
    # 音孔から音が漏れる高さを超えると、管の中へ戻る波が弱まる
    cutoff = character.get("cutoff", 99999)
    leak = 1.0 / (1.0 + np.exp(-np.log2(np.maximum(freq_curve, 1.0) / cutoff)
                               * 2.2))
    if spec.bore == "closed":
        reflection_curve = -abs(spec.reflection) * (1.0 - 0.16 * leak)
        even_base = 0.045
    else:
        reflection_curve = -0.66 * abs(spec.reflection) * (1.0 - 0.16 * leak)
        even_base = {"reed": 0.40, "lip": 0.38, "jet": 0.30}[spec.core]
        if spec.key in ("horn", "euphonium", "tuba", "bassoon"):
            even_base = 0.34
    even_curve = even_base * (0.72 + 0.55 * bright)
    # 弁の開閉は上下対称ではない。円錐管・金管・フルートでは
    # その非対称さが偶数倍音を生む。クラリネットでは弱くする。
    asym_base = 0.025 if spec.bore == "closed" else {
        "reed": -0.30, "lip": 0.34, "jet": 0.20}[spec.core]
    asym_curve = asym_base * (0.65 + 0.65 * bright)
    exc_mix_curve = spec.exc_mix * (0.86 + 0.28 * bright)
    steep_base = {"lip": 0.09, "reed": 0.035, "jet": 0.015}[spec.core]
    steep_curve = steep_base * bright ** 2
    # リード・唇・噴流の重さによる、開き方の遅れ
    state_hz = {"reed": 1700.0, "lip": 720.0, "jet": 4200.0}[spec.core]
    if spec.key in ("oboe", "bassoon"):
        state_hz = 2200.0
    state_coeff = 1.0 - np.exp(-2.0 * np.pi * state_hz / sample_rate)
    core = {"reed": CORE_REED, "lip": CORE_LIP, "jet": CORE_JET}[spec.core]
    # 空気の噴流は、強く吹くほど速く進んで縁に届く。
    # そのため遅れは強弱で短くなり、音程と音域の境目に効く。
    jet_delay_curve = delay_curve * (0.90 - 0.06 * bright)
    # 弁と管の釣り合いで振幅が決まる分を増やし、飽和への依存を減らす
    saturation = spec.saturation * (1.0 if spec.core == "jet" else 0.72)
    signal = _sustained_kernel(
        delay_curve, a_curve, breath_curve, core, spec.stiffness,
        exc_mix_curve, reflection_curve, steep_curve, spec.dp_scale,
        spec.noise_gain * noise_scale, saturation, state_coeff, seed,
        jet_delay_curve, even_curve, asym_curve)
    # ベルや音孔から音が出るとき、高い成分ほど外へ出やすい
    radiation = character.get("radiation", 0.3)
    derivative = np.gradient(signal) * sample_rate / (2.0 * np.pi * 900.0)
    signal = signal + radiation * 0.55 * (0.55 + 0.7 * float(np.mean(bright))) \
        * derivative
    mean_bright = float(np.mean(bright))
    cutoff_hz = min(spec.radiation_hz * 0.72 * (0.72 + 0.62 * mean_bright),
                    sample_rate * 0.45)
    if mute:
        # ミュートはベルに詰め物をして、高い音を吸い、音量も落とす。
        # ただし完全に暗くはならず、少し鼻にかかった響きが残る。
        cutoff_hz = min(cutoff_hz, 1250.0)
    signal = sosfilt(_lowpass_sos(round(cutoff_hz, 1), sample_rate), signal)
    if not mute:
        for formant_hz, gain_db in character.get("formants", []):
            # よく鳴る高さは音域で少しだけ移り、強く吹くと目立つ
            shifted = formant_hz * (0.92 + 0.16 * register)
            signal = sosfilt(
                _peaking_sos(round(shifted, 1),
                             gain_db * (0.45 + 0.35 * mean_bright),
                             sample_rate, q=1.15), signal)
    else:
        signal = sosfilt(_peaking_sos(950.0, 3.0, sample_rate, q=1.2), signal)
        signal = signal * 0.55
    return signal * 0.58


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
                                      sample_rate, seed=7,
                                      brightness=dynamic)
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
