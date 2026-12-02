#!/usr/bin/env bash
# 마디 1-바: 합친 2B(가지 A 어댑터)로 방식 넷(bl, ga2, nb, nc)을 요청을 하나씩 보내 두 자료에서 두 번씩 판독한다(PREREG.md 3절).
# 1-마 pod/start.sh와 같은 준비(사진 풀기, vLLM 0.33.0 설치, 모델 복사, 어댑터 합치기) 뒤 read_seq.py를 한 프로세스로 돌린다(모델을 한 번 올림).
#   순서: 35클립 r1 → 11편 r1 → 35클립 r2 → 11편 r2
# 볼륨의 s15p31e109-564-ingfix-seq/ 아래에만 쓴다. 구간·사진·모델·어댑터는 읽기만. 끝나거나 LIMIT_MIN분(기본 120)이 지나면 스스로 삭제한다. 키·토큰은 다루지 않는다.
set -u
R=/workspace/s15p31e109-564-ingfix-seq
L=$R/logs; O=$R/out; mkdir -p "$L" "$O"; rm -f "$R/DONE"
T=$L/timings.tsv
W=/root/run/seq
mark() { echo -e "$(date -u +%s)\t$1" >> "$T"; echo "[$(date -u +%FT%TZ)] $1"; sync; }
ID=$(tr "\0" "\n" < /proc/1/environ | sed -n "s/^RUNPOD_POD_ID=//p")
save() { mkdir -p "$O"; (cd $W/out 2>/dev/null && tar --exclude='merged*' -cf - . | tar -xf - -C "$O"); sync; }
selfstop() { mark "self_stop_$1"; save; sleep 10; runpodctl remove pod "$ID" >> "$L/self_stop.log" 2>&1 || runpodctl stop pod "$ID" >> "$L/self_stop.log" 2>&1; }
( sleep $(( ${LIMIT_MIN:-120} * 60 )); selfstop watchdog ) &
( while sleep 120; do save; done ) &
mark start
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
DS="--ds locked=$W/locked/jobs.json,$W/locked/frames --ds ek11=$W/jobs_ek11.json,$W/ek11/frames"
timeout 5400 python read_seq.py --model $W/out/merged_ga $DS --seq locked:1,ek11:1,locked:2,ek11:2 --out out/runs --tag p1 > "$L/read_p1.log" 2>&1; mark read_p1_rc_$?; save
rm -rf $W/out/merged_ga
mark DONE
touch $R/DONE
selfstop done
sleep infinity
