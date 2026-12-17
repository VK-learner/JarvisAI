#!/usr/bin/env bash
# Builds whisper.cpp with CUDA (Jetson Orin = sm_87) into ~/src/whisper.cpp and downloads small.en.
# Takes ~30-40 min on the Orin Nano. Safe to re-run.
set -euo pipefail
export PATH=/usr/local/cuda/bin:$PATH
mkdir -p ~/src && cd ~/src
[ -d whisper.cpp ] || git clone --depth 1 https://github.com/ggml-org/whisper.cpp
cd whisper.cpp
cmake -B build -DGGML_CUDA=1 -DCMAKE_CUDA_ARCHITECTURES=87 -DCMAKE_BUILD_TYPE=Release -DWHISPER_BUILD_TESTS=OFF
cmake --build build -j4 --config Release --target whisper-server whisper-cli
[ -s models/ggml-small.en.bin ] || curl -fL -o models/ggml-small.en.bin \
  https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-small.en.bin
ls -lh build/bin/whisper-server models/ggml-small.en.bin
