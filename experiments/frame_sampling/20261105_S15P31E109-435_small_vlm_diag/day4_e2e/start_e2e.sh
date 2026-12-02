#!/usr/bin/env bash
# S15P31E109-480 전체 파이프라인 비교 Pod(RTX PRO 6000). 볼륨의 s15p31e109-435/day4/ 아래에만 쓴다.
# 끝나거나 LIMIT_MIN분이 지나면 스스로 삭제(실패 시 정지). 키·토큰은 다루지 않는다(공개 모델·공개 PyPI).
set -u
R=/workspace/s15p31e109-435
D=$R/day4
L=$D/logs; O=$D/out; mkdir -p "$L" "$O"
T=$L/timings.tsv
W=/root/run/s15/day4/w
mark() { echo -e "$(date -u +%s)\t$1" >> "$T"; echo "[$(date -u +%FT%TZ)] $1"; sync; }
ID=$(tr "\0" "\n" < /proc/1/environ | sed -n "s/^RUNPOD_POD_ID=//p")
save() { cp -r $W/day4_e2e/runs/. "$O/" 2>/dev/null; sync; }
selfstop() { mark "self_stop_$1"; save; sleep 10; runpodctl remove pod "$ID" >> "$L/self_stop.log" 2>&1 || runpodctl stop pod "$ID" >> "$L/self_stop.log" 2>&1; }
( sleep $(( ${LIMIT_MIN:-60} * 60 )); selfstop watchdog ) &
mark start_$(date -u +%H%M)
nvidia-smi --query-gpu=name,memory.total --format=csv > "$L/gpu.txt" 2>&1

mkdir -p $W /root/hf/hub $W/day4_e2e/runs
cp -r $D/code/. $W/
cp -r $R/day1/frames $W/frames; cp $R/day1/frames_manifest.json $W/
mkdir -p /root/f1 && tar -xf $R/day2/frames_dev10_1s.tar -C /root/f1
mark copy_frames_done
python -m pip install -q uv > /dev/null 2>&1
( timeout 1200 bash -c "uv venv -q /root/venv-vllm && VIRTUAL_ENV=/root/venv-vllm uv pip install -q vllm==0.33.0 nvidia-ml-py huggingface_hub ninja" > "$L/pip_vllm.log" 2>&1; mark pip_vllm_rc_$? ) &
P1=$!
( timeout 1200 bash -c "uv venv -q /root/venv-eg && VIRTUAL_ENV=/root/venv-eg uv pip install -q 'sentence-transformers[image]>=6' 'transformers>=5' pillow" > "$L/pip_eg.log" 2>&1; mark pip_eg_rc_$? ) &
P2=$!
for m in models--Qwen--Qwen3.5-2B models--Qwen--Qwen3.5-0.8B models--Qwen--Qwen3.5-27B; do cp -rL /workspace/hf-435/hub/$m /root/hf/hub/; done
mark copy_models_done
export HF_HOME=/root/hf HF_HUB_DISABLE_TELEMETRY=1 PYTHONUNBUFFERED=1

# 1) EG2 임베딩 시간 (모델은 공개, 허브에서 받는다)
wait $P2
mark eg_start
HF_HUB_OFFLINE=0 timeout 1800 /root/venv-eg/bin/python $W/day4_e2e/egemma_time.py --frames /root/f1 --ref $W/day4_e2e/ref_npy --out $W/day4_e2e/runs/egemma_time.json > "$L/egemma.log" 2>&1
mark eg_end_rc_$?; save

wait $P1
export PATH=/root/venv-vllm/bin:$PATH VLLM_USE_FLASHINFER_SAMPLER=0
cd $W
export WS=$W HF_HUB_OFFLINE=1 FRAMES_DIR=$W/frames FRAMES_MANIFEST=$W/frames_manifest.json
REV2=15852e8c16360a2fea060d615a32b45270f8a8fc; REV08=2fc06364715b967f1860aea9cf38778875588b17; REV27=fc05daec18b0a78c049392ed2e771dde82bdf654
run() { local tag=$1; shift; mark start_$tag; timeout 1500 /root/venv-vllm/bin/python "$@" > "$L/$tag.log" 2>&1; mark end_${tag}_rc_$?; save; }

# 2) 영상 한 편씩 판독 시간
run lat_2b day4_e2e/read_clip_latency.py --model Qwen/Qwen3.5-2B --revision $REV2 --tag 2b_bf16 --out day4_e2e/runs/latency/2b_bf16.json
run lat_08b day4_e2e/read_clip_latency.py --model Qwen/Qwen3.5-0.8B --revision $REV08 --tag 08b_bf16 --out day4_e2e/runs/latency/08b_bf16.json
run lat_27b day4_e2e/read_clip_latency.py --model Qwen/Qwen3.5-27B --revision $REV27 --tag 27b_bf16 --max-num-seqs 384 --out day4_e2e/runs/latency/27b_bf16.json

# 3) 같은 모델로 묶기(서버만 쓰는 경로)
run grp_2b day4_e2e/group_vllm.py --model Qwen/Qwen3.5-2B --revision $REV2 --reader 2b_bf16 --prompts day4_e2e/group_prompts.json --out day4_e2e/runs/group_server/2b_bf16
run grp_08b day4_e2e/group_vllm.py --model Qwen/Qwen3.5-0.8B --revision $REV08 --reader 0.8b_bf16 --prompts day4_e2e/group_prompts.json --out day4_e2e/runs/group_server/0.8b_bf16
run grp_27b day4_e2e/group_vllm.py --model Qwen/Qwen3.5-27B --revision $REV27 --reader 27b_bf16 --prompts day4_e2e/group_prompts.json --out day4_e2e/runs/group_server/27b_bf16

mark DONE
touch $D/DONE
selfstop done
sleep infinity
