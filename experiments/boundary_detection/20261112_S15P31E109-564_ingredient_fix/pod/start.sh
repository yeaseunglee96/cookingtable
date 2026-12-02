#!/usr/bin/env bash
# 마디 1-라: 합친 2B(가지 A 어댑터) 하나로 기준선·가지 가·가지 나를 두 자료(잠가 두었던 35클립, 공개 요리 영상 11편)에서 판독한다(PREREG.md 4절).
# 볼륨의 s15p31e109-564-ingfix/ 아래에만 쓴다. 구간·사진(s15p31e109-564-locked/, s15p31e109-524-ingr/), 기본 모델(hf-435), 어댑터는 읽기만.
# 영상을 다시 자르지 않는다. 끝나거나 LIMIT_MIN분(기본 90)이 지나면 스스로 삭제한다. 키·토큰은 다루지 않는다.
set -u
R=/workspace/s15p31e109-564-ingfix
L=$R/logs; O=$R/out; mkdir -p "$L" "$O"; rm -f "$L/timings.tsv" "$R/DONE"
T=$L/timings.tsv
W=/root/run/ingfix
mark() { echo -e "$(date -u +%s)\t$1" >> "$T"; echo "[$(date -u +%FT%TZ)] $1"; sync; }
ID=$(tr "\0" "\n" < /proc/1/environ | sed -n "s/^RUNPOD_POD_ID=//p")
save() { mkdir -p "$O"; (cd $W/out 2>/dev/null && tar --exclude='merged*' -cf - . | tar -xf - -C "$O"); sync; }
selfstop() { mark "self_stop_$1"; save; df -h /workspace > "$L/df_end.txt" 2>&1; sleep 10; runpodctl remove pod "$ID" >> "$L/self_stop.log" 2>&1 || runpodctl stop pod "$ID" >> "$L/self_stop.log" 2>&1; }
( sleep $(( ${LIMIT_MIN:-90} * 60 )); selfstop watchdog ) &
mark start
df -h /workspace > "$L/df_start.txt" 2>&1
which runpodctl > "$L/runpodctl.txt" 2>&1
mkdir -p $W/out $W/locked $W/ek11 /root/hf/hub/models--Qwen--Qwen3.5-2B/snapshots /root/hf/hub/models--Qwen--Qwen3.5-2B/refs
cp -r $R/code/. $W/
cp /workspace/s15p31e109-564-locked/out/jobs.json $W/locked/jobs.json
tar --no-same-owner -xf /workspace/s15p31e109-564-locked/frames_rep.tar -C $W/locked/
tar --no-same-owner -xf /workspace/s15p31e109-524-ingr/frames5.tar -C $W/ek11/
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
(cd $W/out/merged_ga && sha256sum *.safetensors > "$L/merged_sha256.txt" 2>&1)
timeout 1500 python read_fix.py --model $W/out/merged_ga --jobs $W/locked/jobs.json --frames $W/locked/frames --out out/locked > "$L/read_locked.log" 2>&1; mark read_locked_rc_$?; save
timeout 1200 python read_fix.py --model $W/out/merged_ga --jobs $W/jobs_ek11.json --frames $W/ek11/frames --out out/ek11 > "$L/read_ek11.log" 2>&1; mark read_ek11_rc_$?; save
rm -rf $W/out/merged_ga
mark DONE
touch $R/DONE
selfstop done
sleep infinity
