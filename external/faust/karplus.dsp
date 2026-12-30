// Karplus-Strong弦。pm.ks(弦長[m], 減衰 0-1, 励振信号)。
// gateを押すたびにインパルスで弦をはじく。
import("stdfaust.lib");
pm = library("physmodels.lib");

declare name "karplus";
declare description "physmodels.lib の pm.ks による撥弦の例";

freq = hslider("freq[unit:Hz]", 220, 55, 880, 0.01) : si.smoo;
damping = hslider("damping", 0.02, 0, 1, 0.01); // 小さいほど長く鳴る
gain = hslider("gain", 0.8, 0, 1, 0.01);
gate = button("gate");

// 周波数を弦長に換算して渡す
length = pm.f2l(freq);
excitation = pm.impulseExcitation(gate) * gain;

process = pm.ks(length, damping, excitation) <: _, _;
