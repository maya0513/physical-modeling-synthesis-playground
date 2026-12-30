// クラリネット。pm.clarinetModel(管長[m], 息圧 0-1, リード剛性 0-1, ベル開口 0-1)。
// トーンホールは無く、管長で音高が決まる。gateで息圧を上げる。
import("stdfaust.lib");
pm = library("physmodels.lib");

declare name "clarinet";
declare description "physmodels.lib の pm.clarinetModel による管楽器の例";

freq = hslider("freq[unit:Hz]", 220, 80, 880, 0.01) : si.smoo;
reedStiffness = hslider("reedStiffness", 0.5, 0, 1, 0.01);
bellOpening = hslider("bellOpening", 0.5, 0, 1, 0.01);
gain = hslider("gain", 0.5, 0, 1, 0.01);
gate = button("gate");

// 息圧はgateを平滑化した信号。立ち上がりを緩くすると息の音が増える
pressure = gate : si.smooth(ba.tau2pole(0.05));

process = pm.clarinetModel(pm.f2l(freq), pressure, reedStiffness, bellOpening)
          * gain <: _, _;
