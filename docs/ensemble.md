# 吹奏楽の合奏を既製楽器で組み立てる

既製の楽器を使って吹奏楽の合奏を組み立て、同じ試験曲を
3つの音源で聴き比べられるようにしたもの。音そのものを作る
コードは書いていない。書いたのは、試験曲の音符、役割ごとの
音量、人数分のばらつき、左右の位置、ホールの響きへの送りと
いった「指示と混ぜ方」だけ。

試験曲はどちらもオリジナル。

- **コラール**：8小節。ゆっくりした和音の移り変わり。旋律は
  フルート、内声はクラリネット・サックス・金管、低音はチューバなど。
- **ポップス風断片**：8小節。サックスの旋律、低音とドラムと
  リズムギターの土台、後打ちの管楽器、トランペットの合いの手。

音量は、平均の大きさでそろえてある。

## 試聴音源

| 曲 | Csound中心 | OpenHorn | MuseScore General（録音音源） |
| --- | --- | --- | --- |
| コラール | [ensemble-csound-chorale.wav](../examples/ensemble-csound-chorale.wav) | [ensemble-openhorn-chorale.wav](../examples/ensemble-openhorn-chorale.wav) | [ensemble-musescore-chorale.wav](../examples/ensemble-musescore-chorale.wav) |
| ポップス風断片 | [ensemble-csound-pops.wav](../examples/ensemble-csound-pops.wav) | [ensemble-openhorn-pops.wav](../examples/ensemble-openhorn-pops.wav) | [ensemble-musescore-pops.wav](../examples/ensemble-musescore-pops.wav) |

## Csound中心

Csoundに入っている既製楽器（STKという楽器部品集のものを含む）を
主力にし、ギターだけFaust付属の既製ギターで補った
（`scripts/render_ensemble.py`）。

| パート | 使った既製楽器 | 備考 |
| --- | --- | --- |
| フルート | STKFlute | |
| クラリネット | STKClarinet | |
| オーボエ | STKClarinet | 代用。オーボエ専用が無い |
| サックス | STKSaxofony | サックス風 |
| バスクラリネット | STKSaxofony（低音） | 代用 |
| トランペット／ホルン／トロンボーン／ユーフォニアム／チューバ | STKBrass | 区別なし。明るさの上限と音の高さで差を付けただけ |
| マリンバ／ヴィブラフォン | Csoundの marimba / vibes | |
| ギター | Faust付属 guitarMIDI | |
| バスドラム | STKModalBar（低い板） | 代用 |
| スネア／ハイハット | STKShakers（振る打楽器） | 代用 |

人数分のばらつきとして、同じパートの奏者ごとに音程を数セント
（半音の100分の1が1セント）、タイミングを数ミリ秒ずらした。
役割ごとの音量、左右の位置、ホールの響き（Csoundの reverbsc）
への送り量もパートごとに変えた。

限界は次のとおり。

- ビブラートが付けられない。Csound経由のSTK楽器は、音の高さを
  鳴らしている途中で変える受け付け方が無い。強弱も外側で音量を
  変える形になる。
- オーボエ、ファゴット、ピッコロ、金管の区別、ティンパニ・
  スネア・バスドラム・シンバルの専用品が無い。
- タンギングやミュートなどの奏法は入っていない。

## OpenHorn

管の中の空気の柱を計算する管楽器の物理モデル集。
入手元はGitHub（gazillion101/openhorn）、ライセンスは
Apache-2.0。研究の試作品で、作者自身が完成品ではないと
書いている。

画面なしで音声ファイルを作る道具（replay）があり、入力は
時刻と音符と「息の強さ」の列。楽譜からその列を作る変換は
`scripts/render_openhorn.py` に書いた。息の強さで音色が
連続的に変わり、ビブラートも付けられる。

使った楽器は、フルート、オーボエ、クラリネット、アルトと
テナーのサックス、トランペット、ホルン、トロンボーン、
チューバ。金管と木管の区別があるのはこの音源だけ。

ファゴット、ユーフォニアム、打楽器、マリンバ、ギターは無い。
バスクラリネットはバリトンサックス、ユーフォニアムは
トロンボーンで代用した。打楽器とギターとマリンバは入れて
いないので、ポップス風断片は管楽器だけの音になっている。

入れ方は、取得してRustで組み立てる形。取得物は
`.local/openhorn` に置き、gitには入れない。Rustはmiseで
固定している。

## MuseScore General（録音音源）

楽器の録音を再生する方式で、物理モデルではない。
鳴らす道具はFluidSynth、録音音源はMuseScore General
（aptのパッケージ `musescore-general-soundfont`、MIT）。

サックスを含め吹奏楽の編成を一通りまかなえ、オーボエも
金管の区別も打楽器の専用の音もある。人数分のばらつきは
入れていない。同じ音の録音を重ねても厚みにならないため。

## 比較

| 観点 | Csound中心 | OpenHorn | MuseScore General |
| --- | --- | --- | --- |
| 方式 | 物理モデル | 物理モデル | 録音の再生 |
| 楽器のそろい具合 | クラリネット、フルート、サックス風、マリンバ、ギターは専用品。オーボエと金管の区別と打楽器専用品が無い | 管楽器の区別が一番ある。打楽器とファゴット、ユーフォニアムが無い | 一通りそろう |
| 入れやすさ | aptで入る | 取得して組み立てる | aptで入る |
| 再生成 | `just ensemble` | `just openhorn`（取得物が要る） | `just ensemble` |
| 奏法の変化 | 強弱は外側の音量だけ。ビブラート不可 | 息の強さで音色が変わる。ビブラート可 | 音量と響きだけ |

管楽器はOpenHorn、打楽器とギターはCsoundとFaustの既製楽器で
補う組み合わせが、物理モデルで吹奏楽の編成に一番近い。

## 再現手順

```sh
sudo apt install csound csound-plugins faust libsndfile1-dev \
  fluidsynth musescore-general-soundfont
mise install
just ensemble   # Csound中心と録音音源の合奏音源を examples/ に置く
just openhorn   # OpenHornの合奏音源を置く。取得物が要る
just check      # 音源が無音でないか確認する
```

録音音源は、MuseScore Generalが入っていればそれを、無ければ
FluidR3_GMを使う。サンプルの実体はリポジトリに含めていない。
