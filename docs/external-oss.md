# 外部の物理モデリング実装

このリポジトリの外にある実装の位置づけと、試用してよい範囲の記録。
ライセンスは確認できたものだけを書き、確認できていないものは「不明」とする。
GPL / AGPL のコードは移植もコピーもしない。試用は「その処理系の上で自分の
コードを書いて鳴らす」ことまでで、実装の中身は一般知識と公式ドキュメントの
範囲で理解する。

| 対象 | 位置づけ・方式 | ライセンス | 試用 |
| --- | --- | --- | --- |
| Faust `physmodels.lib`（接頭辞 `pm`） | Faust 標準ライブラリの一部。導波管・質量ばね・モーダルなど、部品から組み立てる方式。`pm.ks`、`pm.clarinetModel`、`pm.modalModel` のような完成モデルもある | LGPL-2.1 以降。ただし例外条項があり、`import` してコンパイルした生成コードのライセンスは自由に選べる | 可。`external/faust/` の例 |
| mesh2faust | 3D オブジェクトの体積メッシュに有限要素解析を行い、モード情報（周波数とゲイン）を埋め込んだ Faust のモーダルモデルを生成するツール。Faust Physical Modeling Toolkit のもう一方 | 不明（同梱ライブラリのライセンスが混在し、単一の表示を確認できていない） | 未試用。生成物の扱いを決めてから |
| STK（Synthesis ToolKit） | Perry R. Cook と Gary P. Scavone の C++ クラス集。クラリネット・フルート・弓弦・撥弦などの導波管モデルを含む、古典的な参照実装 | MIT に近い許容型（SPDX では MIT-STK）。導波管モデルは Stanford / Yamaha 等の特許に触れる可能性がある旨がドキュメントにある | 可。ChucK 経由で使う |
| ChucK | 強く時間付けされたリアルタイム音響言語。STK の楽器が UGen（`Clarinet`、`Flute`、`Bowed` など）として内蔵されている | MIT と GPL-2.0 以降のデュアルライセンス（2024 年に GPL のみから変更） | 可。`external/chuck/` の例 |
| Csound | オーケストラ／スコア形式の音響言語。`wgclar`、`wgflute` は Cook のモデルを Csound 向けに書き直したもの、`pluck` は Karplus-Strong | LGPL-2.1 以降 | 可。`external/csound/` の例 |
| Mutable Instruments Elements | モーダルシンセサイザ（Eurorack）。励振部と共振器が一台に入った完成ボイス | STM32F 向けコードは MIT（AVR 向けは GPL-3.0、ハードウェアは CC-BY-SA-3.0） | ハードウェアは未試用。コードは参照可 |
| Mutable Instruments Rings | 共振器（Eurorack）。Elements の共振器側を切り出したもの | 同上 | 同上 |
| Mutable Instruments Plaits | マクロオシレータ（Eurorack）。16 の合成モデルのうち 2 つが物理モデル系 | 同上 | 同上 |
| RipplerX | モーダル系のプラグインシンセ。共振器 2 基を直列／並列に結合し、共振器モデル 9 種（弦・梁・膜・板・マリンバ・開管・閉管など）、1 基あたり最大 64 部分音。Windows / Linux / macOS 向け VST3 / LV2（macOS は AU も） | GPL-3.0 | **試用せず記録のみ** |
| MechanOdd | ポリフォニックな物理モデルシンセプラグイン（VST3 / CLAP / AU、JUCE 製）。弦・板・膜・梁の共振器をフィードバック行列で相互に励振する | AGPL-3.0 | **試用せず記録のみ** |
| TopModel | 新しく小さい物理モデルシンセプラグイン（VST3 / CLAP / Standalone、JUCE 製）。励振部と共振体の組み合わせをうたう | GPL-3.0 | **試用せず記録のみ** |
| Toritan123/free-physical-modeling-synth | ブラウザで動くデモ。AudioWorklet でサンプルごとに計算し、ピアノ・撥弦・弓弦・管・打楽器などを鳴らす。MIDI ファイル再生もある | 不明（第三者の一覧では MIT とされるが、リポジトリ自体で確認できていない） | ブラウザで聴くのは可。コードの流用はしない |

## Faust physmodels.lib と mesh2faust

`physmodels.lib` は部品（弦、管、リード、ベル、弓など）を双方向の
ブロック図でつなぐ設計で、完成モデルはその組み合わせとして書かれている。
このリポジトリの例は完成モデルを呼ぶだけの短いもので、部品の組み立ては
まだ試していない。モーダル系の `pm.modalModel` はライブラリ内では
未分類（TODO）の節にある。

mesh2faust は「形からモードを計算する」側の道具で、鐘やマリンバのバーの
ように線形な物体に向く。生成される Faust コードにはモードの周波数と
ゲインが数値として埋め込まれるので、使う場合は生成物のライセンスの扱いを
先に決める必要がある。

## STK、ChucK、Csound

三つとも Cook 周辺の古典モデルの系譜で、同じ楽器が別の形で現れる。
STK は C++ のクラス集、ChucK はそれを UGen として取り込んだ言語、
Csound の `wgclar` / `wgflute` は Cook のモデルを書き直した opcode。
パラメータの名前と範囲（リード剛性、ジェット遅延、弓圧など）はほぼ共通で、
モデル同士の聞き比べがしやすい。

## Mutable Instruments（Elements / Rings / Plaits）

三機種とも励振部と共振器の分離が軸になっている。コードは
[pichenettes/eurorack](https://github.com/pichenettes/eurorack) にあり、
README の区分では STM32F 向けコードが MIT、AVR 向けが GPL-3.0、
ハードウェアが CC-BY-SA-3.0。移植を考える場合は、対象ファイルがどの区分に
入るかをファイル単位で確認し、MIT の著作権表示を残す。

- Elements: 左半分が励振部（弓・息・打撃の 3 系統を混ぜる）、右半分が
  共振器。共振器は 64 個のゼロ遅延フィードバック型ステートバリアブル
  フィルタによるモーダルフィルタバンクで、形状（板・弦・管・椀など）を
  補間する。外部入力を励振部側と共振器側のどちらにも入れられる。
- Rings: Elements の共振器側だけを取り出したもの。励振は外部入力か
  内部の短い励振に任せる。共振器はモーダル、共鳴弦（コムフィルタによる
  仮想弦の束）、非線形／非整数倍音弦（Karplus-Strong の拡張）の 3 種。
  ポリフォニーは 1 / 2 / 4 音で、増やすと倍音数が減る場合がある。
  モーダル側のモード数は確認できていない。
- Plaits: 16 モデルのマクロオシレータで、物理モデル系は非整数倍音弦
  （Rings の非線形弦に相当）とモーダル共振器（Rings のモーダルに相当）の
  2 つ。トリガ入力が無いときは塵状ノイズで励振し続け、励振信号そのものが
  AUX 出力に出る。STM32F373 上で動くため、Rings よりポリフォニーは絞られる。

参考になるのは、励振と共振を分けて両方に外部信号を入れられる形と、
モード数やポリフォニーを処理量と引き換えに調整している点。

## 記録のみのもの

RipplerX（GPL-3.0）、MechanOdd（AGPL-3.0）、TopModel（GPL-3.0）は
試用せず、存在と方式の記録だけを残す。いずれもプラグイン形式で、
試用にはDAWのある環境が要るため、このリポジトリの範囲では扱わない。いずれもモーダル／共振器中心の
プラグインで、励振部と共振器の分離という点では Elements 系と同じ問題を
扱っている。コードを読む場合も、実装の移植やコピーはしない。

## ブラウザデモ

Toritan123/free-physical-modeling-synth は、インストール無しで
「物理モデルだけで楽器一式が鳴る」感触を確かめるのに向く。
ライセンスは未確認なので、聴くことと、方式の観察までにとどめる。

## 実際に鳴らしたもの

Faust / ChucK / Csound / STK は apt で入れて、`external/` の例を描画した。
音源は `examples/external-*.wav`、生成は `just external`
（`scripts/render_external.py`）。確認した版は Faust 2.70.3、
ChucK 1.5.2.1、Csound 6.18.1、STK 4.6.2（Ubuntu 24.04 の apt）。
STK自体はChucK内蔵のUGen経由で使った。

- Faust `pm.ks` は damping が小さいほど長く鳴る。既定値を0.02にしてある。
- Faustのモーダル鐘は、宣言名の都合で制御名に接頭辞が付く
  （`-bell-gate`）。描画スクリプト側で吸収している。
- ChucKの弓弦は220Hz指定でも高次倍音が強く、自作の擦弦より明るい。

## 出典

- physmodels.lib 本体（ライセンス文と各関数の説明）:
  <https://raw.githubusercontent.com/grame-cncm/faustlibraries/master/physmodels.lib>
- Faust Physical Modeling Toolkit: <https://ccrma.stanford.edu/~rmichon/pmFaust/>
- mesh2faust の論文: <https://ccrma.stanford.edu/~rmichon/publications/doc/ICMC17-mtf.pdf>
- STK のライセンス: <https://github.com/thestk/stk/blob/master/LICENSE>
- ChucK の STK UGen 一覧: <https://chuck.cs.princeton.edu/doc/reference/ugens-stk.html>
- ChucK のライセンス変更: <https://chuck.cs.princeton.edu/release/VERSIONS>
- Csound マニュアル: <https://csound.com/docs/manual/wgclar.html>、
  <https://csound.com/docs/manual/wgflute.html>、
  <https://csound.com/docs/manual/pluck.html>
- Csound 本体: <https://github.com/csound/csound>
- Mutable Instruments: <https://github.com/pichenettes/eurorack>、
  Plaits の文書: <https://pichenettes.github.io/mutable-instruments-documentation/modules/plaits/>
- TopModel: <https://github.com/mtyas/TopModel>
- RipplerX は tiagolr/ripplerx、MechanOdd は odoare/Mechanodd、
  ブラウザデモは Toritan123/free-physical-modeling-synth（いずれも GitHub）
