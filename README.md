# physical-modeling-synthesis-playground

弦や管や皮がどう震えるかを計算して音を作る方式（物理モデリング）の
既製楽器を鳴らした試聴音源集。

## 収録内容

- [ドレミファソラシド（全音源）](docs/scale.md) —
  収録した全ての音源で、ドレミファソラシド（C4からC5）を
  1つずつ別々に鳴らしたもの。全部で59件。
  内訳は、Csound16件、ChucK8件、Faust8件、SuperCollider2件、
  OpenHorn11件、MuseScore General（録音音源）14件。
- [お正月の音楽](docs/new-year.md) —
  『春の海』冒頭、『越天楽』、童謡『お正月』の3曲。

音源ファイルは `examples/scale/` と `examples/new-year/` にある。

## 実行方法

miseで python / uv / just / rust のバージョンを固定している。
楽器の道具はaptで入れる。

```sh
sudo apt install csound csound-plugins chuck faust libsndfile1-dev \
  supercollider sc3-plugins fluidsynth musescore-general-soundfont
mise install
just scale     # 全音源でドレミファソラシドを鳴らす
just new-year  # お正月の音楽3曲を作る
just check     # 音源が無音でないか確認する
```

OpenHornはaptに無いため、`.local/openhorn` に取得して組み立てる。
道具が入っていない分は飛ばされる。

## ライセンスと出典

試作集のため、このリポジトリ自体にライセンスは付けていない。
鳴らしている楽器は各OSSのものである。GPL/AGPLのコードは
自分のコードに取り込んでいない（道具として鳴らすだけ）。
『越天楽』の演奏は雅楽譜プレイヤー（MIT）による。
