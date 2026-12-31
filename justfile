# 開発コマンドはここに置く。miseで入れたpython / uv / justを使う前提。
# 例: mise install && just trials && just check
# 楽器の道具（csound / chuck / faust / supercollider）はaptで入れる。

default:
    @just --list

# 依存をuv.lockどおりに入れる（今はPython標準ライブラリだけ）
setup:
    uv sync --locked

# 既製楽器を同じフレーズで鳴らして examples/ に置く。入っていない道具は飛ばす
trials:
    uv run --locked python -u scripts/render_trials.py

# 案B（OpenHorn）で合奏を組み立てて examples/ に置く。
# 前提: .local/openhorn に取得物があり、replayを組み立て済み
openhorn:
    uv run --locked python -u scripts/render_openhorn.py

# 今使える全ての音源でドレミファソラシドを別々に鳴らす
scale:
    uv run --locked python -u scripts/render_scale.py

# 音源が無音や直流張り付きでないか確認する
check:
    uv run --locked python -u scripts/render_trials.py --check

# 案A（Csound中心）と案C（録音音源）で合奏を組み立てて examples/ に置く
ensemble:
    uv run --locked python -u scripts/render_ensemble.py

# 生成物を掃除する（examples/ の音源は残す）
clean:
    rm -rf .pytest_cache
    find . -name __pycache__ -type d -prune -exec rm -rf {} +
