#!/usr/bin/env bash
# Every run recorded in README.md, in the order it was executed. GPU must be otherwise idle.
set -euo pipefail
cd "$(dirname "$0")"
PY=${PY:-../../../../Robotable/.venv-gpu/Scripts/python.exe}
SUB="sha256-7146 sha256-6ab4 sha256-03c4"   # h264 1080p 120 s, av1 720x1280 219 s, h264 720p 216 s
run() { "$PY" -X utf8 run.py "$@" 2>&1 | grep -v -e 'Loading weights' -e Warning; }

PHASE=${1:-1}
if [ "$PHASE" = 1 ]; then
# Ablation on 3 videos: one change at a time, then combined.
run extract --run a1_base       --videos $SUB
run extract --run a2_gpuprep    --videos $SUB --gpu-prep
run extract --run a3_sdpa       --videos $SUB --sdpa
run extract --run a4_sdpa_prep  --videos $SUB --sdpa --gpu-prep
run extract --run a5_batch8     --videos $SUB --sdpa --gpu-prep --batch 8
run extract --run a6_batch16    --videos $SUB --sdpa --gpu-prep --batch 16
run extract --run a7_nvdec      --videos $SUB --sdpa --gpu-prep --nvdec
run extract --run a8_pipeline   --videos $SUB --sdpa --gpu-prep --nvdec --pipeline
run frames  --run frames_check  --videos $SUB
for r in a1_base a2_gpuprep a3_sdpa a4_sdpa_prep a5_batch8 a6_batch16 a7_nvdec a8_pipeline; do run compare --run $r; done
fi

if [ "$PHASE" = 2 ]; then
# NVDEC was slower in phase 1, so the pipeline is retried with software decoding, then with the cuDNN SDPA kernel
# (7% faster than the default memory-efficient kernel in a 10-batch micro-benchmark). The final setting runs on all 15.
run extract --run a9_pipeline_sw --videos $SUB --sdpa --gpu-prep --pipeline
run extract --run a10_cudnn      --videos $SUB --sdpa --gpu-prep --pipeline --sdpa-backend cudnn
run extract --run f1_final_all15 --sdpa --gpu-prep --pipeline --sdpa-backend cudnn
for r in a1_base a2_gpuprep a3_sdpa a4_sdpa_prep a5_batch8 a6_batch16 a7_nvdec a8_pipeline a9_pipeline_sw a10_cudnn f1_final_all15; do run compare --run $r; done
fi

if [ "$PHASE" = 3 ]; then
# Does the small candidate change of the final setting move F1 on the Dataset labels? (CPU only)
run f1 --run f1_final_all15
fi
