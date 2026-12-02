#!/usr/bin/env bash
# 마디 4-14(S15P31E109-714) 포드. 볼륨 s15p31e109-714-27b-distill/ 아래에만 쓴다. 27B(hf-435), 입력 사진(701 data.tar), 학습 원본(559 sources)은 읽기만.
# 순서: 0단계 선생 채점(23편) → 기준 못 넘으면 멈춤 → 1단계 학습 영상 선생 답 → LoRA 학습 → 합치기 → 2단계 빠른 설정 채점(23편 한 편씩).
# 단계마다 볼륨에 결과가 있으면 건너뛴다(다시 띄워도 이어서 한다). 끝나거나 LIMIT_MIN분이 지나면 스스로 삭제. 키·토큰은 다루지 않는다.
set -u
R=/workspace/s15p31e109-714-27b-distill
L=$R/logs; O=$R/out; mkdir -p "$L" "$O"; T=$L/timings.tsv
ID=$(tr "\0" "\n" < /proc/1/environ | sed -n "s/^RUNPOD_POD_ID=//p")
mark() { echo -e "$(date -u +%s)\t$1" >> "$T"; echo "[$(date -u +%FT%TZ)] $1"; sync; }
save() { mkdir -p /root/out; cp -ru /root/out/. "$O"/ 2>/dev/null; sync; }
selfstop() { mark "self_stop_$1"; save; sleep 10; runpodctl remove pod "$ID" >> "$L/self_stop.log" 2>&1 || runpodctl stop pod "$ID" >> "$L/self_stop.log" 2>&1; }
( sleep $(( ${LIMIT_MIN:-400} * 60 )); selfstop watchdog ) &
( while sleep 60; do save; done ) &
( while sleep 10; do echo "$(date -u +%s),$(nvidia-smi --query-gpu=memory.used,utilization.gpu --format=csv,noheader 2>/dev/null)" >> "$L/gpu_mem.log"; done ) &
mark start
nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv > "$L/gpu.txt" 2>&1; nproc > "$L/nproc.txt"; free -g > "$L/mem.txt"
W=/root/code; mkdir -p $W /root/out /root/data /root/train; cp -r $R/code/. $W/
cp -ru $O/. /root/out/ 2>/dev/null
python -m pip install -q uv > "$L/pip_uv.log" 2>&1
( timeout 1500 bash -c "uv venv -q /root/venv && VIRTUAL_ENV=/root/venv uv pip install -q vllm==0.33.0 pillow peft accelerate imageio-ffmpeg==0.8.1"; echo "rc=$?" ) > "$L/pip.log" 2>&1 &
PV=$!
SNAP=fc05daec18b0a78c049392ed2e771dde82bdf654
M=/root/hf/hub/models--Qwen--Qwen3.5-27B/snapshots/$SNAP
( mkdir -p /root/hf/hub/models--Qwen--Qwen3.5-27B/snapshots && cp -rL /workspace/hf-435/hub/models--Qwen--Qwen3.5-27B/snapshots/$SNAP /root/hf/hub/models--Qwen--Qwen3.5-27B/snapshots/; echo "rc=$?" ) > "$L/copy27.log" 2>&1 &
PC=$!
tar --no-same-owner -xf /workspace/s15p31e109-701-apifree/data.tar -C /root/data; mark holdout_frames_rc_$?
wait $PV; mark pip_done_$(tail -1 $L/pip.log)
export PATH=/root/venv/bin:$PATH VLLM_USE_FLASHINFER_SAMPLER=0 HF_HUB_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1 PYTHONUNBUFFERED=1 HF_HOME=/root/hf
uv pip freeze 2>/dev/null | grep -iE "^(torch|transformers|vllm|peft|accelerate)==" > "$L/versions.txt"
if [ -f $R/train_frames.tar ]; then tar --no-same-owner -xf $R/train_frames.tar -C /root/train; mark train_frames_from_volume
else
  timeout 3000 python $W/prep_train_frames.py /workspace $W/train_clips.json /root/train > "$L/prep_train.log" 2>&1; mark prep_train_rc_$?
  (cd /root/train && tar -cf $R/train_frames.tar .); mark train_frames_saved
fi
wait $PC; mark copy27_done_$(tail -1 $L/copy27.log); df -h /root > "$L/df.txt"

serve() {  # $1 = 모델 폴더, $2 = 로그 이름, 나머지 = 덧붙일 인자. 4-7 (나)와 같은 vLLM 설정
  local mp=$1 lg=$2; shift 2
  vllm serve $mp --served-model-name q27 --port 8100 --max-model-len 65536 --limit-mm-per-prompt '{"image":16}' --gpu-memory-utilization 0.9 --seed 0 --max-num-seqs 32 --generation-config vllm "$@" > "$L/$lg.log" 2>&1 &
  VP=$!
  for i in $(seq 1 900); do curl -sf localhost:8100/health >/dev/null && return 0; kill -0 $VP 2>/dev/null || return 1; sleep 2; done
  return 1
}
stopserve() { kill $VP 2>/dev/null; sleep 5; pkill -f "vllm serve" 2>/dev/null; for i in $(seq 1 60); do nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits | awk '{exit !($1<2000)}' && break; sleep 2; done; }

# ---- 0단계와 1단계 선생 답 (원래 27B, 생각 켬) ----
if [ ! -f $O/TEACHER_TRAIN_DONE ]; then
  serve $M vllm_teacher || { mark vllm_teacher_failed; selfstop vllm_failed; sleep infinity; }
  mark teacher_ready
  if [ ! -f $O/stage0.json ]; then
    python $W/teacher.py --data /root/data --out /root/out/teacher_holdout > "$L/teacher_holdout.log" 2>&1; mark teacher_holdout_rc_$?
    python $W/score714.py teacher /root/out/teacher_holdout /root/data/manifest.json | tail -1 > /root/out/stage0.json; save; mark stage0_scored
  fi
  cp /root/out/stage0.json $O/stage0.json 2>/dev/null
  if ! python -c "import json,sys; sys.exit(0 if json.load(open('/root/out/stage0.json'))['stage0_pass'] else 1)"; then
    mark stage0_no_teacher; touch $R/DONE_NO_TEACHER; selfstop no_teacher; sleep infinity
  fi
  mark stage0_pass
  python $W/teacher.py --data /root/train --out /root/out/teacher_train > "$L/teacher_train.log" 2>&1; mark teacher_train_rc_$?
  touch /root/out/TEACHER_TRAIN_DONE; save
  stopserve; mark teacher_stopped
fi

# ---- 학습 ----
if [ ! -f $O/TRAIN_DONE ]; then
  PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True MAX_TRAIN_MIN=${TRAIN_MIN:-90} timeout 7200 python $W/train_27b.py --model $M --frames /root/train/frames \
    --manifest /root/train/manifest.json --teacher /root/out/teacher_train --out /root/out/train > "$L/train.log" 2>&1
  rc=$?; mark train_rc_$rc
  [ $rc -ne 0 ] && { save; selfstop train_failed; sleep infinity; }
  touch /root/out/TRAIN_DONE; save
fi
AD=$(ls -d /root/out/train/ckpt_ep* | sort | tail -1); echo "$AD" > /root/out/adapter_used.txt
(cd $AD && sha256sum * > /root/out/adapter_sha256.txt); save; mark adapter_$(basename $AD)

# ---- 합치기와 2단계 (빠른 설정 = 4-7 (나) 그대로, 한 편씩) ----
timeout 2400 python $W/merge.py $M $AD /root/merged > "$L/merge.log" 2>&1; mark merge_rc_$?
if serve /root/merged vllm_student; then mark student_ready_merged; echo merged > /root/out/student_mode.txt
else
  mark merged_serve_failed; stopserve
  serve $M vllm_student_lora --enable-lora --max-lora-rank 16 --lora-modules distill=$AD || { mark lora_serve_failed; selfstop serve_failed; sleep infinity; }
  echo lora > /root/out/student_mode.txt; mark student_ready_lora
  sed -i 's/ask = chat_fn(8100, "q27", max_tokens=16000)/ask = chat_fn(8100, "distill", max_tokens=16000)/' $W/run_pod.py
fi
python $W/run_pod.py --path b --data /root/data --out /root/out/student --phases seq > "$L/student.log" 2>&1; mark student_rc_$?
python $W/score714.py student /root/out/student/seq /root/data/manifest.json | tail -1 > /root/out/stage2.json
save; touch $R/DONE; mark DONE
selfstop done
sleep infinity
