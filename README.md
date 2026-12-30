# physical-modeling-synthesis-playground

物理モデリング音源（physical modeling synthesis）の試作集。
発音の仕組みを数式で表して、計算で音を作る方式を、代表的な系統ごとに
小さく実装し、聴き比べられる音源と図を残したもの。

まず聴くなら [examples/tour.wav](examples/tour.wav)。
方式の違いが分かる順に代表音をつないである。
吹奏楽の合奏描画（楽譜からオフライン描画）は
[docs/ensemble.md](docs/ensemble.md) にあり、
まず聴くなら `examples/ensemble-guitar-ab.wav`
（旧ギターと新ギターの聴き比べ）と
`examples/ensemble-pops-fragment.wav`
（サックス旋律とリズムギターを含むポップス風断片）。
ギター単体は `examples/ensemble-guitar.wav`。
全音源の索引と聴く順番は [docs/listening.md](docs/listening.md)、
各方式の仕組みと比較は [docs/methods.md](docs/methods.md)。

## 構成

方式ごとに、コード・音源・説明の置き場をそろえている。

| 方式 | コード | 音源の接頭辞 | 概要 |
| --- | --- | --- | --- |
| Karplus-Strong撥弦 | `src/pmsynth/karplus.py` | `examples/karplus-*.wav` | 遅延線と低域通過フィルタのループ |
| モーダル合成 | `src/pmsynth/modal.py` | `examples/modal-*.wav` | 固有振動モードごとの減衰共振器 |
| 導波管の持続音 | `src/pmsynth/waveguide.py` | `examples/waveguide-*.wav` | クラリネット、フルート、擦弦 |
| 質量・ばね | `src/pmsynth/mass_spring.py` | `examples/mass-spring-*.wav` | 質点とばねのネットワーク |
| 有限差分 | `src/pmsynth/fdtd.py` | `examples/fdtd-*.wav` | 膜と板の偏微分方程式を格子で解く |
| 微分可能な適合 | `src/pmsynth/fit.py` | `examples/fit-*.wav` | 目標音にモードを勾配で合わせる |
| 外部OSS比較 | `external/` | `examples/external-*.wav` | Faust / ChucK / Csound の例 |
| 吹奏楽の合奏 | `src/pmsynth/{score,performance,instruments,guitar,percussion,ensemble}.py` | `examples/ensemble-*.wav` | MusicXMLから全部のパートを描画 |

共通部品は `src/pmsynth/audio.py`（WAV書き出し）と
`src/pmsynth/analysis.py`（音高・倍音・減衰・明るさの測定）。
生成スクリプトは `scripts/`、テストは `tests/`、
ブラウザで触れる単一HTMLのデモは [demo/index.html](demo/index.html)。
外部実装の位置づけとライセンスは [docs/external-oss.md](docs/external-oss.md)。

![代表音のスペクトログラム](docs/figures/spectrograms.png)

## 実行方法

miseで python / uv / just のバージョンを固定している
（`mise.toml`）。Python依存は `pyproject.toml` と `uv.lock` で固定。

```sh
mise install
just setup     # uv sync --locked
just check     # テストと測定
just examples  # 代表音源と図を再生成（数分かかる）
just sweep     # パラメータ掃引の音源を examples/sweeps/ に生成
just external  # Faust / ChucK / Csound の例を描画（入っている分だけ）
just ensemble  # 吹奏楽の合奏音源と較正図を生成
```

justのレシピ一覧は `just --list`。開発コマンドは `justfile` に置く。

外部OSSの描画には、別途 Faust / ChucK / Csound が要る
（Faustは libsndfile の開発用ヘッダも）。入っていない道具は飛ばされる。

## ライセンスと出典

試作集のため、ライセンスは付けていない。
実装は論文・本・一般知識から書いたもので、外部コードの移植やコピーは
していない。各方式の出典は [docs/methods.md](docs/methods.md) に、
外部実装のライセンス確認は [docs/external-oss.md](docs/external-oss.md) にある。
