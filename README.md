# physical-modeling-synthesis-playground

弦や管や皮がどう震えるかを計算して音を作る方式（物理モデリング）の
既製楽器を試す場所。他の人が作って公開している楽器や道具（OSS）を
そのまま鳴らし、吹奏楽の合奏に使えるかを聴き比べる。

## まず聴くもの

同じ試験曲を、3つの音源で鳴らした合奏。

| 曲 | Csound中心 | OpenHorn | MuseScore General（録音音源） |
| --- | --- | --- | --- |
| コラール | [ensemble-csound-chorale.wav](examples/ensemble-csound-chorale.wav) | [ensemble-openhorn-chorale.wav](examples/ensemble-openhorn-chorale.wav) | [ensemble-musescore-chorale.wav](examples/ensemble-musescore-chorale.wav) |
| ポップス風断片 | [ensemble-csound-pops.wav](examples/ensemble-csound-pops.wav) | [ensemble-openhorn-pops.wav](examples/ensemble-openhorn-pops.wav) | [ensemble-musescore-pops.wav](examples/ensemble-musescore-pops.wav) |

楽器単体は、ドレミファソラシドを全音源で鳴らした
[docs/scale.md](docs/scale.md) の一覧から聴ける。

## 文書

- [docs/oss.md](docs/oss.md)：既製の物理モデル楽器の一覧と、
  鳴らせた楽器の試聴音源
- [docs/ensemble.md](docs/ensemble.md)：吹奏楽の合奏の組み立てと比較
- [docs/scale.md](docs/scale.md)：ドレミファソラシドの全音源一覧

## 構成

| 置き場 | 中身 |
| --- | --- |
| `scripts/render_trials.py` | 既製楽器を同じフレーズで鳴らす |
| `scripts/render_scale.py` | 全音源でドレミファソラシドを鳴らす |
| `scripts/render_ensemble.py` | Csound中心と録音音源の合奏を組み立てる |
| `scripts/render_openhorn.py` | OpenHornの合奏を組み立てる |
| `examples/` | 試聴音源（WAV） |

スクリプトが書くのは、音符、強弱、人数分のばらつき、左右の位置、
響きへの送りといった指示と混ぜ方だけ。音そのものは各音源が作る。

## 実行方法

miseで python / uv / just / rust のバージョンを固定している
（`mise.toml`）。楽器の道具はaptで入れる。

```sh
sudo apt install csound csound-plugins chuck faust libsndfile1-dev \
  supercollider sc3-plugins fluidsynth musescore-general-soundfont
mise install
just trials     # 既製楽器を同じフレーズで鳴らして examples/ に置く
just scale      # 全音源でドレミファソラシドを鳴らす
just ensemble   # Csound中心と録音音源の合奏音源を置く
just openhorn   # OpenHornの合奏音源を置く（取得物が要る）
just check      # 音源が無音でないか確認する
```

OpenHornはaptに無いため、`.local/openhorn` に取得して組み立てる。
手順は [docs/ensemble.md](docs/ensemble.md) にある。
道具が入っていない分は飛ばされる。justのレシピ一覧は `just --list`。

## ライセンスと出典

試作集のため、このリポジトリ自体にライセンスは付けていない。
鳴らしている楽器は各OSSのもので、ライセンスは
[docs/oss.md](docs/oss.md) の一覧に記録した。GPL/AGPLのコードは
自分のコードに取り込んでいない（道具として鳴らすだけ）。
