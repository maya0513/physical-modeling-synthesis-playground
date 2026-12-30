# 聴き比べの索引

音源はすべて `examples/` にある。ファイル名は「方式-内容.wav」。
音量はピークでそろえてあるので、大きさの違いは音色の違いとして聴ける。

## まず聴く順番

1. `tour.wav` — 撥弦、棒、鐘、クラリネット、フルート、擦弦、
   質量・ばね弦、有限差分の膜、有限差分の板をこの順につないだもの。
   減衰音と持続音、整数倍音と非整数倍音の違いをまず掴む。
2. `karplus-pluck-220.wav` と `karplus-pick-center-220.wav` —
   弦の真ん中をはじくと偶数倍音が消えて、音が丸くなる。
3. `modal-bar-220.wav`、`modal-bell-220.wav`、`modal-membrane-196.wav` —
   モード比が整数倍でない物体。鐘はプライム（220Hz）の下に
   ハム（110Hz）がいる。
4. `waveguide-clarinet-breath-swell.wav` と
   `waveguide-bowed-force-curve.wav` — 発音途中で息圧・弓圧を変えた例。
   励振側を触れるのが持続音モデルの要点。
5. `fit-target-bar-220.wav` と `fit-fitted-bar-220.wav` —
   目標音と、初期値をずらしたモードを勾配で合わせた音。
6. `external-*.wav` — 同じ楽器を Faust / ChucK / Csound で鳴らしたもの。
   自作の簡易版と古典実装の差を聴く。

## 吹奏楽の合奏

詳細は [ensemble.md](ensemble.md)。

- `ensemble-guitar-ab.wav` — 旧ギターと新ギターを続けて聴ける。
  弾いた瞬間の音と、細かい音が残る長さを比べる
- `ensemble-pops-fragment.wav` — ポップス風断片12小節、54人。
  サックス旋律、低音とドラムとリズムギターの土台、後打ち、
  トランペットの合いの手という役割分担を聴く
- `ensemble-pops-fragment-before.wav` — ギター作り直し前のポップス断片
- `ensemble-chorale.wav` — コラール8小節、46人
- `ensemble-chorale-before-rebuild.wav` — 全体を作り直す前のコラール。
  音のつながりと旋律の出方を比べる
- `ensemble-chorale-before.wav` — 役割バランス導入前のコラール
- `ensemble-chorale-single.wav` — 同じ曲を各パート1人（10人）で。
  同じ音を重ねる厚みとの差を聴く
- `ensemble-march-fragment.wav` — マーチ風断片8小節、58人の全編成
- `ensemble-march-fragment-before-rebuild.wav` — 全体を作り直す前のマーチ断片
- `ensemble-march-fragment-before.wav` — 役割バランス導入前のマーチ断片
- `ensemble-guitar.wav` — ギター単体。アコースティックのストローク、
  アルペジオ、エレキのカッティング、エレキの単音リード、
  パームミュートの順
- `ensemble-guitar-before.wav` — 作り直し前のギター単体
- `ensemble-instruments.wav` — 管楽器15種を同じフレーズで順に
  （ピッコロからチューバまで、楽器表の順）
- `ensemble-instruments-before-rebuild.wav` — 作り直し前の管楽器15種
- `ensemble-percussion.wav` — 打楽器13種を順に（ハイハットと
  ライドシンバルを含む）
- `ensemble-percussion-before-rebuild.wav` — 作り直し前の打楽器13種
- `ensemble-techniques.wav` — ミュート、フラッター、グリッサンド、
  フォール、ロール

## 全音源

### Karplus-Strong

- `karplus-pluck-220.wav` — 三角形の初期変位、撥弦位置0.2
- `karplus-pick-center-220.wav` — 撥弦位置0.5。偶数倍音が消える
- `karplus-noise-bright-220.wav` — ノイズ励振で明るい設定
- `karplus-melody.wav` — 短い旋律

### モーダル合成

- `modal-string-220.wav` / `modal-bar-220.wav` / `modal-membrane-196.wav` /
  `modal-plate-220.wav` — 物体ごとのモード表
- `modal-tube-open-220.wav` / `modal-tube-closed-220.wav` —
  開管は全倍音、閉管は奇数倍音だけ
- `modal-bell-220.wav` — ハム、プライム、ティアスなどを含む鐘の近似
- `modal-string-inharmonic-110.wav` — 弦の剛性による非調和性
- `modal-bar-melody.wav` — 棒の音で短い旋律

### 導波管の持続音

- `waveguide-clarinet-220.wav` — 奇数倍音が主
- `waveguide-clarinet-breath-swell.wav` — 息圧を上げて戻す
- `waveguide-flute-440.wav` — ジェット駆動
- `waveguide-bowed-220.wav` — 弓の摩擦による自励振動。
  立ち上がりに0.7秒ほどかかり、最初は音高が定まらない
- `waveguide-bowed-force-curve.wav` — 弓圧を上げて戻す

### 質量・ばね

- `mass-spring-string-220.wav` — 1次元鎖
- `mass-spring-string-nonlinear-220.wav` — 硬いマレットと非線形ばね。
  高次成分が増えて金属的になる
- `mass-spring-membrane-196.wav` — 2次元格子

### 有限差分

- `fdtd-membrane-196.wav` — 正方形膜の波動方程式
- `fdtd-plate-220.wav` — 薄板の双調和方程式
- `fdtd-plate-nonlinear-220.wav` — 硬化を入れた板

### 微分可能な適合

- `fit-target-bar-220.wav` — 目標音（既知のモードで作った棒の音）
- `fit-fitted-bar-220.wav` — 周波数を2%ずらした初期値から合わせた音。
  低いモードは戻るが、高いモードは戻りきらない

### 外部OSS

- `external-faust-karplus.wav` / `external-faust-clarinet.wav` /
  `external-faust-modal-bell.wav` — Faust `physmodels.lib`
- `external-chuck-clarinet.wav` / `external-chuck-flute.wav` /
  `external-chuck-bowed.wav` — ChucK内蔵のSTK楽器。途中でパラメータを変える
- `external-csound-wgclar.wav` / `external-csound-wgflute.wav` /
  `external-csound-pluck.wav` — Csoundの導波管opcodeと撥弦

## パラメータ掃引

`just sweep` で `examples/sweeps/` に生成される（gitignore対象）。
値を小さい順に変えた音をつないだファイルで、索引は
`examples/sweeps/index.md` に生成される。
撥弦位置、明るさ、打撃位置、非調和性、息圧、リード剛性、
弓圧、弓速度、非線形性、板の打撃位置の10種。
