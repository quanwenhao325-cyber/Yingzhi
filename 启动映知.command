#!/bin/zsh
set -eu
cd "$(dirname "$0")"
export PYTHONDONTWRITEBYTECODE=1
export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"
if ! .venv/bin/python -c 'import skia,numpy,imageio_ffmpeg,pypdf,sherpa_onnx,opencc,edge_tts,httpx,bs4' >/dev/null 2>&1; then
    echo "正在准备项目独立环境，首次安装需要联网。"
    if command -v uv >/dev/null 2>&1; then
        uv venv --allow-existing --python 3.12 .venv
        uv pip install --python .venv/bin/python -r requirements.txt
    else
        if command -v python3.12 >/dev/null 2>&1; then
            python3.12 -m venv .venv
        elif [[ -x "$HOME/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3" ]]; then
            "$HOME/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3" -m venv .venv
        else
            python3 -m venv .venv
        fi
        .venv/bin/python -m pip install -r requirements.txt
    fi
fi
exec .venv/bin/python app.py "$@"
