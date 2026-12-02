#!/usr/bin/env bash
# Every run recorded in README.md, in the order it was executed. Other heavy CPU/GPU jobs must be stopped.
set -euo pipefail
cd "$(dirname "$0")"
PY=${PY:-../../../../Robotable/.venv-e109run/Scripts/python.exe}
PHASE=${1:-1}

if [ "$PHASE" = 1 ]; then
# Stage 1 (low-level 36d + KTS) on all 20 labelled videos (A 16 Dataset + 4 more spreadsheet videos):
# one worker for per-video cost, then four workers for throughput. Then score both against A and B labels.
"$PY" -X utf8 stage1.py run --run s1_jobs1 --jobs 1
"$PY" -X utf8 stage1.py run --run s1_jobs4 --jobs 4
"$PY" -X utf8 stage1.py evaluate --run s1_jobs1
"$PY" -X utf8 stage1.py evaluate --run s1_jobs4
fi
