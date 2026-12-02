#!/usr/bin/env bash
# 마디 1-마: 합친 2B(가지 A 어댑터)로 기준선(1-잠-1 채택했던 방식)을 같은 포드에서 여러 번 판독한다(PREREG.md 3절).
# 1-라 pod/start.sh와 같은 준비(사진 풀기, vLLM 0.33.0 설치, 모델 복사, 어댑터 합치기) 뒤 read_rerun.py를 두 번(두 프로세스) 돌린다.
#   프로세스 1(같은 서버, 모델 한 번 올림): 35클립 b1 o1 b2 o2 ... b5 o5 → 11편 b1 o1 b2 o2 b3 o3
#   프로세스 2(모델을 다시 올림): 35클립 b6 o6 → 11편 b4 o4   (재기동 뒤 실행. 5번·3번의 통계에는 넣지 않고 따로 적는다)
# 볼륨의 s15p31e109-564-rerun/ 아래에만 쓴다. 구간·사진·모델·어댑터는 읽기만. 끝나거나 LIMIT_MIN분(기본 120)이 지나면 스스로 삭제한다. 키·토큰은 다루지 않는다.
set -u
R=/workspace/s15p31e109-564-rerun
L=$R/logs; O=$R/out; mkdir -p "$L" "$O"; rm -f "$R/DONE"
T=$L/timings.tsv
W=/root/run/rerun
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
S1=locked:b:1,locked:o:1,locked:b:2,locked:o:2,locked:b:3,locked:o:3,locked:b:4,locked:o:4,locked:b:5,locked:o:5,ek11:b:1,ek11:o:1,ek11:b:2,ek11:o:2,ek11:b:3,ek11:o:3
timeout 5400 python read_rerun.py --model $W/out/merged_ga $DS --seq $S1 --out out/runs --tag p1 > "$L/read_p1.log" 2>&1; mark read_p1_rc_$?; save
timeout 1500 python read_rerun.py --model $W/out/merged_ga $DS --seq locked:b:6,locked:o:6,ek11:b:4,ek11:o:4 --out out/runs --tag p2_reload > "$L/read_p2.log" 2>&1; mark read_p2_rc_$?; save
rm -rf $W/out/merged_ga
mark DONE
touch $R/DONE
selfstop done
sleep infinity
