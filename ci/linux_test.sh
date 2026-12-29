#!/usr/bin/env bash
# Linux test run (same as CI). From PowerShell, in the repo root:
#   docker run --rm -v "${PWD}:/src:ro" -v "${PWD}/ci/linux_test.sh:/linux_test.sh:ro" python:3.13-slim bash /linux_test.sh
# libsumo needs X11/GL/atomic/expat runtime libraries even when headless.
set -e
apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends git libx11-6 libxext6 libxrender1 libgl1 libglu1-mesa libxft2 libxcursor1 libxrandr2 libxi6 libfontconfig1 libgomp1 libatomic1 libexpat1 >/dev/null 2>&1
pip install -q --root-user-action=ignore uv==0.13.7
mkdir /work && cd /src && tar --exclude=./.venv --exclude=./cache --exclude=./runs --exclude=./.mypy_cache --exclude=./.pytest_cache --exclude=./.ruff_cache -cf - . | (cd /work && tar -xf -)
cd /work
export UV_PROJECT_ENVIRONMENT=/venv
uv sync --frozen -q
uv run ruff check . && uv run ruff format --check . && uv run mypy | tail -1
uv run python -c "import torch, libsumo; print('torch', torch.__version__, 'cuda', torch.cuda.is_available())"
uv run pytest -q -W ignore -p no:cacheprovider 2>&1 | tail -15
