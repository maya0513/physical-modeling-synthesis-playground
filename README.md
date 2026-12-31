# physical-modeling-synthesis-playground

弦や管や皮がどう震えるかを計算して音を作る方式（物理モデリング）の
既製楽器を試す場所。

以前は楽器を自前で作っていたが、聴いた結果が良くなかったので全部捨て、
他の人が作って公開している既製の楽器や道具（OSS）をそのまま使って
試す方針に変えた。経緯は [docs/pivot.md](docs/pivot.md)、
候補の一覧と素振り結果と、吹奏楽の合奏に使う場合の提案は
[docs/oss.md](docs/oss.md) にある。その提案の案A（Csound中心）と
案C（録音音源）で合奏を組み立てた結果と、案B（OpenHorn）の
未実施の理由は [docs/ensemble.md](docs/ensemble.md) にある。過去の自前実装はgit履歴から辿れる。

まず聴くなら、合奏の聴き比べから。同じ試験曲を案Aと案Cで鳴らした。

- [examples/ensemble-a-pops.wav](examples/ensemble-a-pops.wav)：案Aのポップス風断片
- [examples/ensemble-c-pops.wav](examples/ensemble-c-pops.wav)：案Cのポップス風断片
- [examples/ensemble-a-chorale.wav](examples/ensemble-a-chorale.wav)：案Aのコラール
- [examples/ensemble-c-chorale.wav](examples/ensemble-c-chorale.wav)：案Cのコラール

楽器単体の聴き比べは、同じフレーズで鳴らした音源から。

- [examples/csound-stk-clarinet.wav](examples/csound-stk-clarinet.wav)：クラリネット
- [examples/csound-stk-flute.wav](examples/csound-stk-flute.wav)：フルート
- [examples/csound-stk-saxofony.wav](examples/csound-stk-saxofony.wav)：サックス風
- [examples/csound-stk-brass.wav](examples/csound-stk-brass.wav)：金管一般
- [examples/faust-guitar.wav](examples/faust-guitar.wav)：ギター

全音源は `examples/` にある（Csound / ChucK / Faust / SuperCollider の
出来合い楽器を、同じフレーズで鳴らしたもの）。

## 構成

| 置き場 | 中身 |
| --- | --- |
| `docs/pivot.md` | 方針転換の記録（捨てたものと残したもの） |
| `docs/oss.md` | 既製楽器の一覧、素振り結果、合奏への提案 |
| `docs/ensemble.md` | 案A・案B・案Cの合奏の組み立てと比較 |
| `scripts/render_trials.py` | 既製楽器を呼んで聴き比べ音源を作る接着剤。音そのものは作らない |
| `scripts/render_ensemble.py` | 既製楽器で合奏を組み立てる接着剤。音そのものは作らない |
| `examples/` | 聴き比べ音源（WAV） |

## 実行方法

miseで python / uv / just のバージョンを固定している（`mise.toml`）。
楽器の道具はaptで入れる（宣言的な入れ方）。

```sh
sudo apt install csound csound-plugins chuck faust libsndfile1-dev \
  supercollider sc3-plugins fluidsynth musescore-general-soundfont
mise install
just trials     # 既製楽器を同じフレーズで鳴らして examples/ に置く
just ensemble   # 案Aと案Cの合奏音源を examples/ に置く
just check      # 音源が無音でないか確認する
```

道具が入っていない分は飛ばされる。justのレシピ一覧は `just --list`。
開発コマンドは `justfile` に置く。

## ライセンスと出典

試作集のため、このリポジトリ自体にライセンスは付けていない。
鳴らしている楽器は各OSSのもので、ライセンスは
[docs/oss.md](docs/oss.md) の一覧に記録した。GPL/AGPLのコードは
自分のコードに取り込んでいない（道具として鳴らすだけ）。
