<CsoundSynthesizer>
<CsOptions>
; ファイル出力。リアルタイムで聞く場合は次の行を -odac に替える
-o wgflute.wav -W
</CsOptions>
<CsInstruments>
sr = 44100
ksmps = 32
nchnls = 2
0dbfs = 1

; wgflute: Perry Cook のモデルを Csound 向けに書き直したフルート
;   ares wgflute kamp, kfreq, kjet, iatt, idetk, kngain, kvibf, kvamp [, ifn]
; kjet（エアジェット）は正の値で、0.08 から 0.56 あたりが実用範囲
instr 1
  ifreq = p4
  kjet  = p5
  asig wgflute 0.8, ifreq, kjet, 0.1, 0.1, 0.15, 5.0, 0.05, 1
       outs asig, asig
endin
</CsInstruments>
<CsScore>
f 1 0 16384 10 1          ; ビブラート用の正弦波テーブル
;    開始  長さ  周波数  kjet
i 1  0     2     440     0.32
i 1  2.2   2     660     0.20
i 1  4.4   2     440     0.45
e
</CsScore>
</CsoundSynthesizer>
