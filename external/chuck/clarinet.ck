// ChucK内蔵のSTK Clarinet。reed（リード剛性 0-1）を途中で変える。
// 実行: chuck clarinet.ck
Clarinet clar => Gain g => dac;
0.7 => g.gain;

220.0 => clar.freq;
0.3 => clar.reed;          // 柔らかいリード
0.05 => clar.noiseGain;    // 息のノイズ成分
clar.noteOn(0.8);
1.5::second => now;

0.8 => clar.reed;          // 硬くすると音色と発音のしやすさが変わる
330.0 => clar.freq;
1.5::second => now;

clar.noteOff(0.5);
0.5::second => now;
