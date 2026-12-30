// ChucK内蔵のSTK Flute。jetDelay（ジェット遅延）を途中で変える。
// 実行: chuck flute.ck
Flute flute => Gain g => dac;
0.7 => g.gain;

440.0 => flute.freq;
0.3 => flute.jetDelay;
0.05 => flute.noiseGain;
flute.noteOn(0.8);
1.5::second => now;

0.6 => flute.jetDelay;     // ジェットの遅れを増やすと音高感・音色がずれる
0.15 => flute.noiseGain;   // 息のノイズを増やす
1.5::second => now;

flute.noteOff(0.5);
0.5::second => now;
