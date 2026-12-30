<CsoundSynthesizer>
<CsOptions>
; ファイル出力。リアルタイムで聞く場合は次の行を -odac に替える
-o pluck.wav -W
</CsOptions>
<CsInstruments>
sr = 44100
ksmps = 32
nchnls = 2
0dbfs = 1

; pluck: Karplus-Strong による撥弦（自然に減衰する）
;   ares pluck kamp, kcps, icps, ifn, imeth [, iparm1] [, iparm2]
; ifn = 0 は初期波形テーブル無し、imeth = 1 は単純平均による減衰
instr 1
  ifreq = p4
  asig pluck 0.8, ifreq, ifreq, 0, 1
       outs asig, asig
endin
</CsInstruments>
<CsScore>
;    開始  長さ  周波数
i 1  0     3     220
i 1  1.5   3     330
i 1  3.0   4     440
e
</CsScore>
</CsoundSynthesizer>
