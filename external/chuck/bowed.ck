// ChucK内蔵のSTK Bowed。bowPressure（弓圧）とbowPosition（弓の位置）を
// 弾いている途中で変える。どちらも 0-1。
// 実行: chuck bowed.ck
Bowed bowed => Gain g => dac;
0.7 => g.gain;

220.0 => bowed.freq;
0.5 => bowed.bowPressure;
0.1 => bowed.bowPosition;  // 駒寄り
bowed.noteOn(0.8);
1.5::second => now;

0.8 => bowed.bowPressure;  // 弓圧を上げる
0.4 => bowed.bowPosition;  // 指板寄りへ移す
1.5::second => now;

bowed.noteOff(0.5);
0.5::second => now;
