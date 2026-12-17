#!/usr/bin/env bash
# Downloads the Kokoro voice model used by JARVIS into models/kokoro/ (~120 MB). Safe to re-run.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p models/kokoro
BASE=https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0
for f in kokoro-v1.0.int8.onnx voices-v1.0.bin; do
  [ -s "models/kokoro/$f" ] || curl -fL -o "models/kokoro/$f" "$BASE/$f"
done
ls -lh models/kokoro
