#!/usr/bin/env bash
# Downloads the Piper voice used by JARVIS into models/piper/
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p models/piper
BASE=https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_GB/alan/medium
for f in en_GB-alan-medium.onnx en_GB-alan-medium.onnx.json; do
  [ -s "models/piper/$f" ] || curl -fL -o "models/piper/$f" "$BASE/$f"
done
ls -lh models/piper
