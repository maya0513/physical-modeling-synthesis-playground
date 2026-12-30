// モーダル合成の鐘。pm.modalModel(モード数, 周波数列, T60列[秒], ゲイン列)。
// 各モードは共振バンドパスフィルタで、インパルスで一斉に励振する。
// 周波数比は鐘らしい非整数倍音を手で置いたもの（実測値ではない）。
import("stdfaust.lib");
pm = library("physmodels.lib");

declare name "modal-bell";
declare description "physmodels.lib の pm.modalModel による鐘の例";

base = hslider("base[unit:Hz]", 440, 110, 880, 0.01);
gain = hslider("gain", 0.8, 0, 1, 0.01);
gate = button("gate");

// hum / prime / tierce / quint / nominal / 上の部分音、のつもりの比
freqs = (base * 0.5, base, base * 1.19, base * 1.5, base * 2.0, base * 2.74);
// 低いモードほど長く残る
t60s = (6.0, 5.0, 3.0, 2.5, 2.0, 1.0);
gains = (0.6, 1.0, 0.5, 0.4, 0.7, 0.3);

process = pm.impulseExcitation(gate)
          : pm.modalModel(6, freqs, t60s, gains)
          * gain <: _, _;
