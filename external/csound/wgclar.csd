<CsoundSynthesizer>
<CsOptions>
; ファイル出力。リアルタイムで聞く場合は次の行を -odac に替える
-o wgclar.wav -W
</CsOptions>
<CsInstruments>
sr = 44100
ksmps = 32
nchnls = 2
0dbfs = 1

; wgclar: Perry Cook のモデルを Csound 向けに書き直したクラリネット
;   ares wgclar kamp, kfreq, kstiff, iatt, idetk, kngain, kvibf, kvamp [, ifn]
; kstiff（リード剛性）は負の値で、-0.44 から -0.18 あたりが実用範囲
instr 1
  ifreq  = p4
  kstiff = p5
  asig wgclar 0.8, ifreq, kstiff, 0.1, 0.1, 0.1, 5.0, 0.05, 1
       outs asig, asig
endin
</CsInstruments>
<CsScore>
f 1 0 16384 10 1          ; ビブラート用の正弦波テーブル
;    開始  長さ  周波数  kstiff
i 1  0     2     220     -0.30
i 1  2.2   2     330     -0.20
i 1  4.4   2     220     -0.40
e
</CsScore>
</CsoundSynthesizer>
