#!/bin/bash
# Collects what is not kept in git: OpenJarvis, its Python packages and the voice models. Run once before the build.
# Needs: git, curl, python3.12 with venv or uv.
set -euo pipefail
cd "$(dirname "$0")"
OPENJARVIS=ef5c562
VOICE=https://huggingface.co/willwade/mms-tts-multilingual-models-onnx/resolve/main/tgk
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT
mkdir -p vendor/python vendor/assets/models

git clone -q "${OPENJARVIS_REPO:-https://github.com/open-jarvis/OpenJarvis.git}" "$TMP/oj"
git -C "$TMP/oj" checkout -q "$OPENJARVIS"
rm -rf vendor/python/*
cp -r "$TMP/oj/src/openjarvis" vendor/python/
cp "$TMP/oj/LICENSE" vendor/python/openjarvis/LICENSE
# Parts for computers and servers; OpenJarvis treats all of them as optional.
(cd vendor/python/openjarvis && rm -rf evals cli server channels connectors telemetry/energy* mining bench daemon recipes \
  skills/data agents/hybrid agents/claude_code_runner agents/templates)
find vendor/python -name __pycache__ -prune -exec rm -rf {} +

python3.12 -m venv "$TMP/venv" 2>/dev/null || uv venv -q --seed --python 3.12 "$TMP/venv"
"$TMP/venv/bin/python" -m pip install -q --no-compile --target vendor/python httpx==0.28.1
rm -rf vendor/python/bin

cp ../assets/tajik_asr/* vendor/assets/models/
mv vendor/assets/models/NOTICE.txt vendor/assets/models/ASR_NOTICE.txt
if [ ! -f vendor/assets/models/tts_back.onnx ]; then
  curl -fsSL -o "$TMP/model.onnx" "$VOICE/model.onnx"
  curl -fsSL -o "$TMP/tokens.txt" "$VOICE/tokens.txt"
  "$TMP/venv/bin/python" -m pip install -q onnx onnxruntime sympy numpy
  "$TMP/venv/bin/python" tools/make_tts.py "$TMP/model.onnx" "$TMP/tokens.txt" vendor/assets/models
  cp "$TMP/tokens.txt" vendor/assets/models/tts_tokens.txt
fi
du -sh vendor/python vendor/assets
