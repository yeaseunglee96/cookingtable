#!/usr/bin/env bash
# S15P31E109-483 9일차 양자화 비교 Pod(RTX PRO 6000, 96GB — 27B BF16과 Int4를 같은 카드에서 재기 위해).
# 볼륨의 s15p31e109-435/q9/ 아래에만 쓴다(day9/는 다른 세션의 LoRA 시험). 끝나거나 LIMIT_MIN분이 지나면 스스로 삭제(실패 시 정지). 키·토큰은 다루지 않는다.
set -u
R=/workspace/s15p31e109-435
D=$R/q9
L=$D/logs; O=$D/out; mkdir -p "$L" "$O"
T=$L/timings.tsv
W=/root/run/s15/q9/w
Q=/root/q
mark() { echo -e "$(date -u +%s)\t$1" >> "$T"; echo "[$(date -u +%FT%TZ)] $1"; sync; }
ID=$(tr "\0" "\n" < /proc/1/environ | sed -n "s/^RUNPOD_POD_ID=//p")
save() { mkdir -p "$O/pod"; cp -r $W/day9_quant/runs/pod/. "$O/pod/" 2>/dev/null; cp $Q/2b-fp8/build_record.json "$O/build_2b-fp8.json" 2>/dev/null; sync; }
selfstop() { mark "self_stop_$1"; save; sleep 10; runpodctl remove pod "$ID" >> "$L/self_stop.log" 2>&1 || runpodctl stop pod "$ID" >> "$L/self_stop.log" 2>&1; }
( sleep $(( ${LIMIT_MIN:-75} * 60 )); selfstop watchdog ) &
mark start_$(date -u +%H%M)
nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv > "$L/gpu.txt" 2>&1
mkdir -p $W $Q /root/hf/hub $W/day9_quant/runs/pod
cp -r $D/code/. $W/
tar -xf $R/day8/day8_frames.tar -C /root/ && mkdir -p $W/frames && cp -r /root/day8_frames/. $W/frames/
tar -xf $R/day2_quant/calib_frames.tar -C $W/
mark copy_frames_done
python -m pip install -q uv > /dev/null 2>&1
( timeout 1200 bash -c "uv venv -q /root/venv-vllm && VIRTUAL_ENV=/root/venv-vllm uv pip install -q vllm==0.33.0 nvidia-ml-py huggingface_hub ninja" > "$L/pip_vllm.log" 2>&1; mark pip_vllm_rc_$? ) &
P_VLLM=$!
( timeout 1200 bash -c "uv venv -q /root/venv-llmc && VIRTUAL_ENV=/root/venv-llmc uv pip install -q llmcompressor datasets pillow torchvision" > "$L/pip_llmc.log" 2>&1; mark pip_llmc_rc_$?
  /root/venv-llmc/bin/python -c "from transformers import Qwen3_5ForConditionalGeneration" > /dev/null 2>&1 || { VIRTUAL_ENV=/root/venv-llmc uv pip install -q "transformers==5.22.1" >> "$L/pip_llmc.log" 2>&1; mark pip_llmc_tf_pin_rc_$?; } ) &
P_LLMC=$!
for m in models--Qwen--Qwen3.5-2B models--Qwen--Qwen3.5-27B; do cp -rL /workspace/hf-435/hub/$m /root/hf/hub/; done
mark copy_models_done
wait $P_VLLM
export HF_HOME=/root/hf HF_HUB_DISABLE_TELEMETRY=1
( HF_HUB_OFFLINE=0 /root/venv-vllm/bin/python -c "from huggingface_hub import snapshot_download as s; s('Qwen/Qwen3.5-27B-GPTQ-Int4', revision='8f0c09f227ae570e79617c6d9172b59df9c16081')" > "$L/hf_int4.log" 2>&1; mark hf_int4_rc_$? ) &
P_DL=$!
cd $W
export PATH=/root/venv-vllm/bin:$PATH VLLM_USE_FLASHINFER_SAMPLER=0 WS=$W HF_HUB_OFFLINE=1 FRAMES_DIR=$W/frames PYTHONUNBUFFERED=1
rd() { local tag=$1; shift; mark read_start_$tag; timeout 1500 /root/venv-vllm/bin/python day9_quant/read_quant.py --tag $tag --out day9_quant/runs/pod "$@" > "$L/read_$tag.log" 2>&1; mark read_end_${tag}_rc_$?; save; }
rd 2b_bf16 --model Qwen/Qwen3.5-2B --revision 15852e8c16360a2fea060d615a32b45270f8a8fc
wait $P_LLMC
mark build_start_2b-fp8
FRAMES_DIR=$W/calib_frames timeout 900 /root/venv-llmc/bin/python day2_quant/quant_build.py --model 2B --scheme fp8 --out $Q/2b-fp8 > "$L/build_2b-fp8.log" 2>&1
mark build_end_2b-fp8_rc_$?
[ -f $Q/2b-fp8/config.json ] && rd 2b_fp8 --model $Q/2b-fp8
rd 27b_bf16 --model Qwen/Qwen3.5-27B --revision fc05daec18b0a78c049392ed2e771dde82bdf654 --max-num-seqs 384
wait $P_DL
rd 27b_int4 --model Qwen/Qwen3.5-27B-GPTQ-Int4 --revision 8f0c09f227ae570e79617c6d9172b59df9c16081 --max-num-seqs 384
mark DONE
touch $D/DONE
selfstop done
sleep infinity
