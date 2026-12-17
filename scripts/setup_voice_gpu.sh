#!/usr/bin/env bash
# Makes ~/src/jarvis-voice-gpu: PyTorch for CUDA 13 (official arm64 build, ~5 GB) + Kokoro, and downloads the
# George voice. Then run desktop/install.sh to start the jarvis-voice service. Safe to re-run.
set -euo pipefail
V=~/src/jarvis-voice-gpu
[ -x "$V/bin/python" ] || python3 -m venv "$V"
"$V/bin/pip" install --index-url https://download.pytorch.org/whl/cu130 torch
"$V/bin/pip" install "kokoro>=0.9" soundfile
cd /tmp && "$V/bin/python" -c "
from kokoro import KPipeline
p = KPipeline(lang_code='b', repo_id='hexgrad/Kokoro-82M', device='cuda')
list(p('Ready.', voice='bm_george'))
print('GPU voice ready')"
