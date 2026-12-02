#!/usr/bin/env bash
# 마디 4-2: 채택한 재료 읽는 방식(1-다-3 가지 (가))을 서비스 사진 조건 세 가지로 판독한다. 모델·지시문·판독 코드는 1-다-3과 같고 사진만 바꾼다.
#   base  = 1-다-3과 같은 사진(목록 448, 고르기 896) 기준선 재측정
#   web   = 웹 조건(고르기 480x270 JPEG 75, 목록 448 JPEG 75)
#   phone = 휴대폰 조건(고르기 1280x720 JPEG 15, 목록 448 JPEG 75)
# 볼륨의 s15p31e109-564-svcinput/ 아래에만 쓴다. 기본 모델(hf-435)과 1-다-1 어댑터는 읽기만.
# 끝나거나 LIMIT_MIN분(기본 90)이 지나면 스스로 삭제한다. 키·토큰은 다루지 않는다.
set -u
R=/workspace/s15p31e109-564-svcinput
L=$R/logs; O=$R/out; mkdir -p "$L" "$O"; rm -f "$L/timings.tsv" "$R/DONE"
T=$L/timings.tsv
W=/root/run/svc
mark() { echo -e "$(date -u +%s)\t$1" >> "$T"; echo "[$(date -u +%FT%TZ)] $1"; sync; }
ID=$(tr "\0" "\n" < /proc/1/environ | sed -n "s/^RUNPOD_POD_ID=//p")
save() { (cd $W/out && tar --exclude='merged*' -cf - . | tar -xf - -C "$O"); sync; }
selfstop() { mark "self_stop_$1"; save; sleep 10; runpodctl remove pod "$ID" >> "$L/self_stop.log" 2>&1 || runpodctl stop pod "$ID" >> "$L/self_stop.log" 2>&1; }
( sleep $(( ${LIMIT_MIN:-90} * 60 )); selfstop watchdog ) &
mark start
which runpodctl > "$L/runpodctl.txt" 2>&1
mkdir -p $W/out $W/svc /root/hf/hub/models--Qwen--Qwen3.5-2B/snapshots /root/hf/hub/models--Qwen--Qwen3.5-2B/refs
cp -r $R/code/. $W/
tar --no-same-owner -xf $R/frames_svc.tar -C $W/svc/
mark copy_frames_done
timeout 1200 bash -c "python -m pip install -q uv && uv venv -q /root/venv-vllm && VIRTUAL_ENV=/root/venv-vllm uv pip install -q vllm==0.33.0 huggingface_hub peft accelerate pillow" > "$L/pip_vllm.log" 2>&1; mark pip_vllm_rc_$?
REV=15852e8c16360a2fea060d615a32b45270f8a8fc
cp -rL /workspace/hf-435/hub/models--Qwen--Qwen3.5-2B/snapshots/$REV /root/hf/hub/models--Qwen--Qwen3.5-2B/snapshots/
echo -n $REV > /root/hf/hub/models--Qwen--Qwen3.5-2B/refs/main
mark copy_models_done
export PATH=/root/venv-vllm/bin:$PATH VLLM_USE_FLASHINFER_SAMPLER=0 HF_HOME=/root/hf HF_HUB_DISABLE_TELEMETRY=1 PYTHONUNBUFFERED=1 HF_HUB_OFFLINE=1
cd $W
nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv > "$L/gpu.txt" 2>&1
uv pip freeze 2>/dev/null | grep -iE "^(torch|transformers|peft|vllm|accelerate)==" > "$L/versions.txt"
timeout 900 python merge_adapter.py --adapter /workspace/s15p31e109-564-lora/out/train_A/ckpt_ep2 --out $W/out/merged_ga > "$L/merge_ga.log" 2>&1; mark merge_ga_rc_$?
read_cond() { # 조건 이름, 고르기 사진 폭. read_vllm.py는 frames/<폭>/... 를 읽으므로 frames를 조건 폴더로 바꿔 건다. 목록은 frames/448.
  ln -sfn $W/svc/$1 $W/frames
  timeout 900 python read_vllm.py --model $W/out/merged_ga --free "" --pick "$2" --out "out/read_$1" > "$L/read_$1.log" 2>&1; mark "read_$1_rc_$?"; save
}
read_cond base 896
read_cond web 480
read_cond phone 1280
rm -rf $W/out/merged_ga
mark DONE
touch $R/DONE
selfstop done
sleep infinity
