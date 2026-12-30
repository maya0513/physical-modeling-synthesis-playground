# 開発コマンドはここに置く。miseで入れたpython / uv / justを使う前提。
# 例: mise install && just setup && just check

default:
    @just --list

# 依存をuv.lockどおりに入れる
setup:
    uv sync --locked

# テスト
test:
    uv run --locked pytest -q

# 聴き比べ用の代表音源と図を生成する（examples/ と docs/figures/）
render: examples

examples:
    uv run --locked python scripts/render_examples.py
    uv run --locked python scripts/make_figures.py

# パラメータ掃引の音源と図を生成する（examples/sweeps/、gitignore対象）
sweep:
    uv run --locked python scripts/render_sweeps.py

# 外部OSS（Faust / ChucK / Csound）の例を描画する。入っていない道具は飛ばす
external:
    uv run --locked python scripts/render_external.py

# 全モデルの測定値を表示する
measure:
    uv run --locked python scripts/measure_all.py

# テストと測定をまとめて確認する
check: test measure

# 生成物を掃除する（examples/ の代表音源は残す）
clean:
    rm -rf examples/sweeps .pytest_cache
    find . -name __pycache__ -type d -prune -exec rm -rf {} +

# 吹奏楽の合奏音源と較正図を生成する（examples/ensemble-*.wav）
ensemble:
    uv run --locked python scripts/render_ensemble.py

# 試験曲のMusicXMLを再生成する（scores/）
scores:
    uv run --locked python scripts/make_scores.py

# 合奏のバランス（パート・役割ごとの寄与、残響比）を測定する
analyze:
    uv run --locked python scripts/analyze_ensemble.py --attack
