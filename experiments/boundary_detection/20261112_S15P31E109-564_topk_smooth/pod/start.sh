#!/usr/bin/env bash
# 마디 1-아: 합친 2B(볼륨의 서빙용 합친 모델, 1-바가 포드에서 합친 것과 가중치 SHA-256이 같음)로 방식 (다)의 고르기 단계 확률을 잰다(PREREG.md 3절).
# 1-바 pod/start.sh와 같은 준비(사진 풀기, vLLM 0.33.0 설치) 뒤, 시험(11편 앞 3구간) → 35클립 → 11편을 한 프로세스로 돈다.
# 볼륨의 s15p31e109-564-topk/ 아래에만 쓴다. 사진·모델·1-바 판독은 읽기만. 끝나거나 LIMIT_MIN분(기본 150)이 지나면 스스로 삭제한다. 키·토큰은 다루지 않는다.
set -u
R=/workspace/s15p31e109-564-topk
L=$R/logs; O=$R/out; mkdir -p "$L" "$O"; rm -f "$R/DONE"
T=$L/timings.tsv
W=/root/run/topk
mark() { echo -e "$(date -u +%s)\t$1" >> "$T"; echo "[$(date -u +%FT%TZ)] $1"; sync; }
ID=$(tr "\0" "\n" < /proc/1/environ | sed -n "s/^RUNPOD_POD_ID=//p")
save() { mkdir -p "$O"; (cd $W/out 2>/dev/null && tar -cf - . | tar -xf - -C "$O"); sync; }
selfstop() { mark "self_stop_$1"; save; sleep 10; runpodctl remove pod "$ID" >> "$L/self_stop.log" 2>&1 || runpodctl stop pod "$ID" >> "$L/self_stop.log" 2>&1; }
( sleep $(( ${LIMIT_MIN:-150} * 60 )); selfstop watchdog ) &
( while sleep 120; do save; done ) &
mark start
which runpodctl > "$L/runpodctl.txt" 2>&1
mkdir -p $W/out $W/locked $W/ek11
cp -r $R/code/. $W/
cp /workspace/s15p31e109-564-locked/out/jobs.json $W/locked/jobs.json
tar --no-same-owner -xf /workspace/s15p31e109-564-locked/frames_rep.tar -C $W/locked/
tar --no-same-owner -xf /workspace/s15p31e109-524-ingr/frames5.tar -C $W/ek11/
for d in locked ek11; do cp /workspace/s15p31e109-564-ingfix-seq/out/runs/$d/r1/lists.json $W/$d/lists_seq_r1.json; done
mark copy_frames_done
timeout 1200 bash -c "python -m pip install -q uv && uv venv -q /root/venv-vllm && VIRTUAL_ENV=/root/venv-vllm uv pip install -q vllm==0.33.0 huggingface_hub pillow" > "$L/pip_vllm.log" 2>&1; mark pip_vllm_rc_$?
M=/root/model; cp -r /workspace/s15p31e109-serving/models/ingr_trainA_ep2_merged $M
(cd $M && sha256sum model.safetensors > "$L/model_sha256.txt" 2>&1)
mark copy_model_done
export PATH=/root/venv-vllm/bin:$PATH VLLM_USE_FLASHINFER_SAMPLER=0 HF_HOME=/root/hf HF_HUB_DISABLE_TELEMETRY=1 PYTHONUNBUFFERED=1 HF_HUB_OFFLINE=1
cd $W
nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv > "$L/gpu.txt" 2>&1
uv pip freeze 2>/dev/null | grep -iE "^(torch|transformers|vllm)==" > "$L/versions.txt"
EK="ek11=$W/jobs_ek11.json,$W/ek11/frames,$W/ek11/lists_seq_r1.json"
LK="locked=$W/locked/jobs.json,$W/locked/frames,$W/locked/lists_seq_r1.json"
timeout 900 python read_topk.py --model $M --ds "$EK" --out out/test --limit 3 > "$L/read_test.log" 2>&1; mark read_test_rc_$?; save
if python -c "import json,sys; r=json.load(open('out/test/ek11/run.json')); sys.exit(1 if r.get('prefix_mismatch') else 0)"; then
  timeout 6000 python read_topk.py --model $M --ds "$LK" --ds "$EK" --out out/main > "$L/read_main.log" 2>&1; mark read_main_rc_$?; save
else
  mark test_prefix_mismatch_stop
fi
mark DONE
touch $R/DONE
selfstop done
sleep infinity
