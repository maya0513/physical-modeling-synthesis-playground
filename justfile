# 開発コマンドはここに置く。miseで入れたpython / uv / justを使う前提。
# 例: mise install && just scale && just check
# 楽器の道具（csound / chuck / faust / supercollider）はaptで入れる。

default:
    @just --list

# 依存をuv.lockどおりに入れる（今はPython標準ライブラリだけ）
setup:
    uv sync --locked

# 今使える全ての音源でドレミファソラシドを別々に鳴らす
scale:
    uv run --locked python -u scripts/render_scale.py

# お正月の音楽3曲を作る
new-year:
    uv run --locked python -u scripts/render_new_year.py

# 音源が無音や直流張り付きでないか確認する
check:
    uv run --locked python -u scripts/render_trials.py --check

# 生成物を掃除する（examples/ の音源は残す）
clean:
    rm -rf .pytest_cache
    find . -name __pycache__ -type d -prune -exec rm -rf {} +
