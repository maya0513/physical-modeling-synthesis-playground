# 既製の物理モデル楽器の一覧と素振り結果

2026-12-31 調査・試用。自前の楽器は捨てた（[方針転換の記録](pivot.md)）。
ここでは、他の人が作って公開している既製の楽器や道具（OSS）を探し、
入れられるものは実際に入れて、同じ短いフレーズ
（ド・ミ・ソ・ミ・ラ・ソ・ミ・レ・ド、最後の音だけ長く伸ばす）で
鳴らした結果をまとめる。音源は `examples/` にある。

言葉の説明を先に置く。

- **物理モデル**：弦や管や皮がどう震えるかを計算して音を作る方式。
  録音を再生するのではない。
- **プラグイン**：単体では鳴らず、音楽制作ソフト（DAW）や
  「ホスト」と呼ばれる受け皿ソフトの中で鳴らす部品。
- **オフライン描画**：実時間で再生・録音しなくても、楽譜やMIDI
  （音の高さと長さのデータ）を渡すと音声ファイルが直接出てくること。
  合奏を一括で作るにはこれが要る。
- **宣言的に入れる**：aptやmiseのような道具のリストに名前を書いて
  入れる形。配布物を手で置く形や、インストーラを流す形は含めない。
- **ライセンス**：使ってよい条件。GPL/AGPLは「改変して配るなら
  ソースも公開」などの条件が付く。道具として鳴らして音を作るだけなら、
  通常は問題にならない。自分のコードに取り込む場合は別。

## まず聴くべき音源

吹奏楽に近い順。全部同じフレーズなので、音色だけを比べられる。

1. [csound-stk-clarinet.wav](../examples/csound-stk-clarinet.wav)：
   クラリネット（STKという楽器部品集のもの）
2. [csound-stk-flute.wav](../examples/csound-stk-flute.wav)：フルート
3. [csound-stk-saxofony.wav](../examples/csound-stk-saxofony.wav)：
   サックス風
4. [csound-stk-brass.wav](../examples/csound-stk-brass.wav)：
   金管一般（トランペットとチューバの区別はない）
5. [faust-clarinet.wav](../examples/faust-clarinet.wav) /
   [faust-flute.wav](../examples/faust-flute.wav) /
   [faust-brass.wav](../examples/faust-brass.wav)：
   Faust付属の同じ楽器。作り手が違うとどう変わるかの比較
6. [faust-guitar.wav](../examples/faust-guitar.wav)：
   ギター。自前で作って失敗した楽器の既製品
7. [csound-stk-modalbar.wav](../examples/csound-stk-modalbar.wav)：
   マリンバなどの板状打楽器
8. [csound-stk-shakers.wav](../examples/csound-stk-shakers.wav)：
   マラカスなどの振る打楽器

## 一覧

「鳴らせた」欄の○は、このコンピュータで実際に入れて音源を残したもの。
×は鳴らせなかったもので、理由を書く。

### 昔からある道具（aptで入る）

| 候補 | 鳴らせる楽器 | ライセンス | 入れ方 | 鳴らせたか |
| --- | --- | --- | --- | --- |
| Csound 6.18.1 | クラリネット、フルート、金管一般、弦のはじき、マンドリン、マリンバ、ヴィブラフォン、アゴゴベル、小物打楽器。STKの楽器も中から使える（下記） | 主にLGPL-2.1以降 | apt `csound` `csound-plugins` | ○ 16種 |
| STK 4.6.2（楽器部品集） | クラリネット、フルート、サックス風、金管一般、板状打楽器、振る打楽器、弦のはじき、弓で弾く弦、マンドリン、シタール、鐘、リコーダーなど | MIT相当（緩い） | apt `stk`。単体では部品集なので、CsoundかChucK経由で鳴らす | ○（経由） |
| ChucK 1.5.2.1 | STKの楽器の大半（弦のはじき Plucked とドラム Drummer は無い） | GPL-2.0以降 | apt `chuck` | ○ 8種 |
| Faust 2.70.3（physmodels.lib） | フルート、クラリネット、金管一般、ギター3種、ヴァイオリン、マリンバ、ジャンベ、鐘6種、歌声。付属サンプルにはサックス等STK由来のものもある | 部品ごとに混在（LGPL、MIT等） | apt `faust` | ○ 8種 |
| Pure Data 0.54.1 + pmpd | 出来合いの管楽器は無い。「重りとバネ」の部品で弦・板・ゴングなどを作る部品箱 | 本体BSD-3、pmpd未確認 | apt `puredata` `pd-pmpd` | × 部品箱で、既製の楽器が無い。組み立ては自前実装に戻るため見送り |
| SuperCollider 3.13.0 + sc3-plugins | はじく弦、弓で弾く弦、太鼓の皮。管楽器の出来合いは無い | 未確認 | apt `supercollider` `sc3-plugins` | ○ 弦と太鼓の皮の2種だけ |
| BespokeSynth 1.2.1 | はじく弦の部品が1つあるだけ | 未確認 | apt `bespokesynth` | × 画面操作が前提で、画面なしで鳴らす方法が見つからなかった。弦だけなので吹奏楽にも向かない |

Csoundが一番向いている理由は2つある。もともと「楽譜ファイルを読んで
音声ファイルに書き出す」ための道具であることと、STKの楽器も中から
使えるので使える楽器の種類が一番多いこと。

ただし、どれにも**オーボエ、ファゴット、ピッコロ専用のモデルは無い**。
金管も「金管っぽい音」が1種類あるだけで、トランペット／ホルン／
トロンボーン／ユーフォニアム／チューバの区別はない。
ティンパニ、スネアドラム、バスドラム、シンバル専用も無い。
STK公式の自己評価でも、クラリネットとフルートは「かなり良い」、
サックスは「ときどきサックスに聞こえる」、金管は「悪くない」程度。

Faustは楽譜やMIDIファイルを直接読めない（1音ずつ鳴らしてつないだ）。
ChucKもMIDIファイルを直接読む機能は確認できなかった。
Csoundは楽譜ファイルもMIDIファイルも直接読める。

### 管楽器を持つ新しい候補（2026年12月に出てきたばかり）

| 候補 | 鳴らせる楽器 | ライセンス | 入れ方 | 鳴らせたか |
| --- | --- | --- | --- | --- |
| OpenHorn 0.7.0 | サックス4種、クラリネット、オーボエ、フルート、リコーダー、トランペット、トロンボーン、ホルン、チューバなど。管の中の空気の柱を計算する | Apache-2.0（自由） | aptに無い。Linux用プラグインのzipを手で置く形 | × 宣言的に入れられない。息のコントローラーで実時間演奏するためのもので、楽譜から一括で音声ファイルを作れるか未確認。作者自身が「研究の試作品」と書いている |
| PMS（xirtus/pms） | 作者の主張では73種。金管15種、木管11種、弦、ピアノ、打楽器まで全部入り | 未確認（使う前に要確認） | aptに無い。自分で組み立てるか配布物を使う | × 宣言的に入れられない。2026-12-10作成で、主張も音の良さも未検証。「MIDIをWAVに書き出すコマンドがある」という主張が本当なら合奏向き |
| Oscilla | 作者の主張では44種。ホルン、トランペット、トロンボーン、フルート、オーボエ、クラリネット、ピアノ、ギター、ティンパニなど | Apache-2.0 | aptに無い。TypeScript製で、JSON形式の楽譜を渡すとWAVが出る | × 宣言的に入れられない。2026-12-20作成、実験的と明記。音の良さ未検証 |
| Free Physical Modeling Synth（ブラウザ） | ピアノ、ギター・琴・三味線等、フルート・クラリネット・トランペット、ヴァイオリン・チェロ、マリンバ、ドラム。MIDIファイルの128音色に割り当てて再生できる | MIT | ブラウザで開く。コード取得可 | × WAVへの書き出し機能が確認できなかった。コードはAIで書かれ耳で調整したものと明記。管は3種だけ |

### プラグイン形式の共鳴体シンセ（管楽器ではない）

| 候補 | 鳴らせる音 | ライセンス | 入れ方 | 鳴らせたか |
| --- | --- | --- | --- | --- |
| RipplerX | 弦、梁、膜、太鼓の皮、板、マリンバ、開管、閉管の9種の共鳴体。叩く音とノイズで鳴らす | GPL-3.0 | aptに無い。GitHubリリースのzipかソースからビルド | × 宣言的に入れられない。息で持続する管楽器の代わりにはならず、打楽器寄り |
| MechanOdd | 弦、板、膜、梁の共鳴体を組み合わせる。最大8音同時 | AGPL-3.0以降 | aptに無い。リリースのzipを手で置く | × 同上。金属的・打撃的な音向きで、合奏の楽器からは一番遠い |
| TopModel | プリセット265種。鍵盤楽器、撥弦、擦弦、マレットと太鼓（マリンバ、ヴィブラフォン、ティンパニ等）、ベース。管楽器の分類は無い | GPL-3.0（README記載） | aptに無い。リリースのバイナリかビルド | × 同上。打楽器の補充には使えるかもしれない |
| Resonarium | 弦の共鳴体シンセ | GPL-3.0 | aptに無い。ソースからビルド | × 同上。弦・共鳴系で、管楽器は無い。開発は止まっている |
| Mutable Instruments（Elements / Rings / Plaits） | 元は実機モジュールのファームウェア。弓・息・打撃で鳴らす物体、共鳴体、24種の音作り（うち弦・共鳴・太鼓が物理モデル系） | STM32向けコードはMIT | PC移植版（VCV Rack向け Audible Instruments、Cardinal、Unracked）があるが、aptに無い | × 宣言的に入れられない。「息」は息っぽいノイズで共鳴体を鳴らすもので、フルートやクラリネットの代わりではない |
| Surge XT | はじく／弓で弾く弦の発音部が1つ。他は普通のシンセ | GPL-3.0 | aptに無い | × 弦だけ |
| VCV Rack とモジュール | 管の共鳴、ボールとバネの網などの部品。出来合いの管楽器は無い | 無料版GPL-3.0以降、モジュールごとに別 | aptに無い。DAW内で使う版は有料 | × 部品箱。合奏を描く形になっていない |
| sndkit / Sporth | 音の部品集。物理モデルらしいものは人の声の通り道のモデル中心 | MITまたはUnlicense | aptに無い。自分で組み立てる | × 管楽器が無い |

プラグインをDAWなしで鳴らす方法も調べた。jalvとlilv-utilsはaptで
入れたが、jalvは実時間で鳴らす受け皿で、MIDIファイルを渡してWAVを
一気に作る道具ではない。lv2applyは音声ファイルにエフェクトをかける
道具で、楽器プラグインを演奏させられない。Carla（apt候補2.5.8）は
LV2とVST3を読める受け皿だが、画面なしで使えるか未確認で、方式は
実時間再生。plughostという新しい道具はVST3/CLAPプラグインにMIDI
ファイルを渡してWAVを直接書き出せるが、aptに無く `cargo install`
で入れる形で、まだ0.x版。今回のプラグインで動くか未検証。

### 楽器ごとの専用候補（補助用。全部2026年秋以降の新しいもの）

| 候補 | 鳴らせる楽器 | ライセンス | 入れ方 | 鳴らせたか |
| --- | --- | --- | --- | --- |
| Dussek | ピアノ、チェンバロ、ハープ、ギター、マリンバ等の打楽器 | AGPL-3.0 | aptに無い。Linux版配布物あり | × 宣言的に入れられない |
| Unsampled Piano | ピアノ専用。MIDIとオフライン描画に対応と主張 | GPL-3.0 | aptに無い。Linux版あり | × 同上 |
| GRM Guitar | ギター専用。弦、ピック、指、胴、部屋まで計算と主張 | AGPL-3.0 | aptに無い。Linux版あり | × 同上 |
| Thrum（audio_tools内） | エレキギター | AGPL-3.0 | aptに無い。Linux版あり | × 同上 |
| BONKR | ドラム・打楽器124音 | 不明（使う前に要確認） | aptに無い | × 同上 |
| GRM Monolith | 手で叩く太鼓、鐘、フルート類 | AGPL-3.0 | aptに無い。Linux版あり | × 同上 |

### 参考：録音音源と商用音源（物理モデルではない／購入しない）

| 候補 | 位置づけ |
| --- | --- |
| VSCO 2 Community Edition | 木管・金管・弦・打楽器・ピアノがそろった録音音源。CC0（ほぼ自由）。合奏を鳴らす現実的な近道だが、物理モデルではない。2019年が最後の版で保守は止まっている |
| Sonatina Symphonic Orchestra | 同じく録音音源。作った音楽は商用可だが、音源自体の再配布は非商用のみ。古いライセンスで注意が要る |
| MuseScore / MuseSounds | MuseScore本体はGPLのOSS。MuseSoundsは録音音源で基本セット無料だがOSSではなく、MuseScoreの中でしか鳴らせない。aptにあるのは古い3系 |
| KQ Phonelle Woods、SWAM、Pianoteq、Chromaphone | 商用の物理モデル音源。品質の物差しとしての記録のみ。購入・インストールはしていない |

## 素振りで鳴らせた音源の全数

`examples/` に34件ある。全部同じフレーズ、音量はそろえてある。
生成は `just trials`、無音でないかの確認は `just check`。

- Csound（STK経由）：クラリネット、フルート、サックス風、金管一般、
  板状打楽器、弦のはじき、硬い弦のはじき、振る打楽器
- Csound（自身の楽器）：クラリネット、フルート、金管一般、弦のはじき、
  マンドリン、マリンバ、ヴィブラフォン、アゴゴベル
- ChucK（STK）：クラリネット、フルート、サックス風、金管一般、
  板状打楽器、硬い弦のはじき、マンドリン、振る打楽器
- Faust：クラリネット、フルート、金管一般、ギター、ナイロン弦ギター、
  エレキギター、マリンバ、ヴァイオリン
- SuperCollider：はじく弦、太鼓の皮

## 吹奏楽の合奏をOSS中心でやる場合の提案

合奏そのものの組み立ては次回の判断で、ここでは材料だけ出す。

### 現実的な組み合わせ

**案A：今すぐ始められる組み合わせ（Csound中心）**

- 主力はCsound（STKの楽器含む）。楽譜ファイルとMIDIファイルを直接読め、
  音声ファイルに一括で書き出せる。50人分を並べるのも言語の仕組みで書ける。
- Faustはギターやマリンバなど、Csoundに無い音色の補充。
  ただし1音ずつ鳴らしてつなぐ接着剤が要る。
- 弱点は楽器の不足と区別のなさ（下記）。音の良さは聴いて判断してほしい。

**案B：管楽器の区別を狙う組み合わせ（OpenHorn中心、要検証）**

- OpenHornはオーボエ、ホルン、トロンボーン、チューバまで区別がある
  唯一の候補。ただし研究の試作品で、入れ方は手置き、息の強さの指示
  （MIDIのCC2）が要り、楽譜から一括で書き出せるか未確認。
- まず小さな実験で「プラグインにMIDIを渡してWAVが出るか」を確かめる
  必要がある（plughostやCarla経由）。手置きの入れ方を許すかどうかも
  判断が要る。
- PMSとOscillaも主張どおりなら全部入りだが、生まれたばかりで
  音も主張も未検証。試すなら「主張を確かめる実験」として扱う。

**案C：録音音源に寄せる（VSCO2）**

- 物理モデルではないが、管楽器が一通りそろい、CC0で自由に使える。
  「合奏として鳴ること」を優先するなら一番確実。物理モデルでやる
  意味（奏法の連続的な変化など）は失われる。

打楽器の補充としては、TopModel（ティンパニ、マリンバ等）や
RipplerX（膜、板）やMutable Instruments移植版が候補だが、全部
プラグイン形式で、鳴らす受け皿の問題が付いてくる。

### 足りない楽器（案Aの場合）

- オーボエ、ファゴット：代わりが無い。クラリネットやサックス風で
  代用するしかない
- ピッコロ：フルートの高音で代用。音域の端でモデルが破綻しないか要確認
- 金管の区別：全員同じ「金管一般」になる。トランペットとチューバの
  音色差は、音の高さと強さの付け方で作るしかない
- ティンパニ、スネアドラム、バスドラム、シンバル：専用モデルが無い。
  板状打楽器や振る打楽器、太鼓の皮で近づけるか、プラグイン候補や
  録音音源で補うか
- 奏法：タンギング、スラー、ミュート、ホルンの手の開閉はどのモデル
  にも入っていない。強弱とビブラートで近づける形になる

### 自前で残す必要があるもの

楽器の音そのものは既製品に任せても、次は自前の接着剤として残る。
どれも「音を作る」仕事ではなく「指示を渡して混ぜる」仕事。

1. 楽譜読み：MusicXMLやMIDIからパートごとの音符を取り出す
2. 演奏の指示への翻訳：強弱、クレッシェンド、ビブラート、息の強さ、
   アクセントなどを、各楽器が受け取る数値の列に変える
3. 人数分のばらつき：同じモデルを何人も並べると音がそろいすぎて
   合唱のようになる。音程やタイミングを少しずつずらす
4. バランスと響き：パートごとの音量、座席の位置による左右と遅れ、
   ホールの残響を混ぜる
5. 足りない楽器の代用割り当て：オーボエのパートを何で鳴らすか等の表

### 次に決めること

- 素振りの音源を聴いて、案Aの音色で進められるか
- OpenHorn等の手置きプラグインを試す実験を許すか（宣言的でない
  入れ方になる）
- 物理モデルにこだわるか、録音音源（案C）も混ぜてよいか

## 出典

- Faust physmodels.lib: https://faustlibraries.grame.fr/libs/physmodels/
- STK: https://ccrma.stanford.edu/software/stk/usage.html
- ChucK: https://chuck.stanford.edu/doc/program/options.html
- Csound: https://csound.com/docs/manual/MiscExamples.html
- RipplerX: https://github.com/tiagolr/ripplerx
- MechanOdd: https://github.com/odoare/Mechanodd
- TopModel: https://github.com/mtyas/TopModel
- Mutable Instruments移植版: https://library.vcvrack.com/AudibleInstruments 、
  https://github.com/DISTRHO/Cardinal/releases 、
  https://github.com/stevelittlefish/unracked-vst
- ブラウザデモ: https://toritan123.github.io/free-physical-modeling-synth/ 、
  https://github.com/Toritan123/free-physical-modeling-synth
- OpenHorn: https://github.com/gazillion101/openhorn
- PMS: https://github.com/xirtus/pms
- Oscilla: https://github.com/Oscilla-Sound/Oscilla
- Pure Data + pmpd: https://charlesneimog.github.io/Awesome-Pd/libraries/pmpd/
- SuperCollider: https://doc.sccode.org/Classes/DWGPlucked.html 、
  https://dev.docs.supercollider.online/Guides/Non-Realtime-Synthesis.html
- sndkit: https://pbat.ch/sndkit/
- Surge XT: https://surge-synth-team.org/surge-xt/manual-rack/vco/
- BespokeSynth: https://www.bespokesynth.com/docs/index.html
- VCV Rack: https://vcvrack.com/manual/PluginLicensing
- Dussek: https://github.com/ccoors/dussek
- Unsampled Piano: https://github.com/mgth/unsampled-piano
- GRM Guitar: https://github.com/innermost47/grm-guitar-vst
- Thrum: https://github.com/palmereta/audio_tools
- BONKR: https://github.com/andrewfader/bonkr
- GRM Monolith: https://github.com/innermost47/grm-monolith
- VSCO2: https://virtualplaying.com/virtual-playing-orchestra/
- plughost: https://crates.io/crates/plughost
