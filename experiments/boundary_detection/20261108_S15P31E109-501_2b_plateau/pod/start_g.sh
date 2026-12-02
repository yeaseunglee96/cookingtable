#!/usr/bin/env bash
# 501 등록 G: 경계 보상 GRPO 시범(grpo.py). a0f(등록 E 대조 SFT 어댑터)에서 시작.
# 대조는 a0f(개발 0.5591). GRPO 뒤 3초 448px 판독. 볼륨의 s15p31e109-501g/ 아래에만 쓴다. 자동 삭제. 키·토큰은 다루지 않는다.
set -u
R=${R_DIR:-/workspace/s15p31e109-501g}
L=$R/logs; O=$R/out; mkdir -p "$L" "$O"; rm -f "$L/timings.tsv"
T=$L/timings.tsv
W=/root/run/501g
mark() { echo -e "$(date -u +%s)\t$1" >> "$T"; echo "[$(date -u +%FT%TZ)] $1"; sync; }
ID=$(tr "\0" "\n" < /proc/1/environ | sed -n "s/^RUNPOD_POD_ID=//p")
save() { mkdir -p "$O"; (cd $W/out && tar --exclude='merged_ep*' --exclude='opt.pt' -cf - . | tar -xf - -C "$O"); sync; }
selfstop() { mark "self_stop_$1"; save; sleep 10; runpodctl remove pod "$ID" >> "$L/self_stop.log" 2>&1 || runpodctl stop pod "$ID" >> "$L/self_stop.log" 2>&1; }
( sleep $(( ${LIMIT_MIN:-120} * 60 )); selfstop watchdog ) &
mark start
mkdir -p $W/out $W/frames /root/hf/hub
cp -r /workspace/s15p31e109-ek2b/code/. $W/
cp -r $R/code/. $W/
tar -xf /workspace/s15p31e109-ek2b/ek_frames.tar -C $W/frames/
tar -xf /workspace/s15p31e109-ektrain/train_frames.tar -C $W/frames/
tar -xf /workspace/s15p31e109-ektrain6/train_more_frames.tar -C $W/frames/
mark copy_frames_done
timeout 1200 bash -c "python -m pip install -q uv && uv venv -q /root/venv-vllm && VIRTUAL_ENV=/root/venv-vllm uv pip install -q vllm==0.33.0 huggingface_hub peft accelerate" > "$L/pip_vllm.log" 2>&1; mark pip_vllm_rc_$?
# 빠른 커널: fla-core(순수 Triton, transformers 버전 유지), causal-conv1d(맞는 휠이 있으면). 실패해도 계속(대체 경로로 학습).
timeout 900 bash -c "VIRTUAL_ENV=/root/venv-vllm uv pip install fla-core==0.6.0 && VIRTUAL_ENV=/root/venv-vllm uv pip install --no-build-isolation causal-conv1d==1.7.0" > "$L/pip_kernels.log" 2>&1; mark pip_kernels_rc_$?
/root/venv-vllm/bin/python -c "import sys,torch,transformers;from transformers.utils.import_utils import is_flash_linear_attention_available as F,is_causal_conv1d_available as C;print(sys.version.split()[0],torch.__version__,torch.version.cuda,transformers.__version__,'fla',F(),'cconv',C(),torch.cuda.get_device_name(0),torch.cuda.get_device_capability())" > "$L/kernels_check.txt" 2>&1
cp -rL /workspace/hf-435/hub/models--Qwen--Qwen3.5-2B /root/hf/hub/
cp -r /workspace/s15p31e109-501e/out/a0f/ckpt_ep2 /root/a0f
mark copy_models_done
export PATH=/root/venv-vllm/bin:$PATH VLLM_USE_FLASHINFER_SAMPLER=0 HF_HOME=/root/hf HF_HUB_DISABLE_TELEMETRY=1 PYTHONUNBUFFERED=1 HF_HUB_OFFLINE=1
cd $W
export FRAMES_DIR=$W/frames
mark train_g1_start
PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True MAX_TRAIN_MIN=${TRAIN_MIN:-70} timeout 5400 python grpo.py --init /root/a0f --windows grpo_windows.json --out out/g1 --n ${GN:-160} --g 4 --accum 4 --lr 1e-5 > "$L/train_g1.log" 2>&1
mark train_g1_rc_$?
save
echo '{"g1_e3": {"model": "lora", "every": 3}}' > arms_g1.json
FRAMES_MANIFEST=$W/ek_manifest.json timeout 900 python read_w.py --manifest ek_manifest.json --arms arms_g1.json --lora out/g1/ckpt_final --out out/read_g1 > "$L/read_g1.log" 2>&1
mark read_g1_rc_$?
save
mark DONE
touch $R/DONE
selfstop done
sleep infinity
