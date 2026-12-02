#!/usr/bin/env bash
# 마디 1-사: 새로 잠근 24클립(볼륨 s15p31e109-564-lock2/clips, 읽기만)을 대조 → 1초 임베딩 → 구간 → 대표 사진 → 작업 목록(1-잠-1 pod/start.sh 단계 3~5와 같은 순서·같은 설치),
# 그 뒤 1-바와 같은 준비(vLLM 0.33.0, 모델 복사, 가지 A 어댑터 합치기)로 read_seq.py를 한 프로세스로 돌린다(모델을 한 번 올림). 순서: lock2 r1 → lock2 r2.
# read_seq.py는 1-바 파일 그대로라 한 실행 안에서 방식 넷(bl, ga2, nb, nc)을 1-바와 같은 순서로 판독한다. 채점은 bl·nc만 한다(PREREG.md 3절).
# 볼륨의 s15p31e109-564-lock2confirm/ 아래에만 쓴다. 끝나거나 LIMIT_MIN분(기본 120)이 지나면 스스로 삭제한다. 키·토큰은 다루지 않는다.
set -u
R=/workspace/s15p31e109-564-lock2confirm
L=$R/logs; O=$R/out; mkdir -p "$L" "$O"; rm -f "$L/timings.tsv" "$R/DONE"
T=$L/timings.tsv
W=/root/run/lock2
mark() { echo -e "$(date -u +%s)\t$1" >> "$T"; echo "[$(date -u +%FT%TZ)] $1"; sync; }
ID=$(tr "\0" "\n" < /proc/1/environ | sed -n "s/^RUNPOD_POD_ID=//p")
save() {
  mkdir -p "$O"
  (cd $W/out 2>/dev/null && tar --exclude='merged*' -cf - . | tar -xf - -C "$O")
  for f in segments.json jobs.json selection.json; do [ -f $W/$f ] && cp $W/$f "$O/"; done
  [ -f $W/work/clip_check.json ] && cp $W/work/clip_check.json "$O/"
  sync
}
selfstop() { mark "self_stop_$1"; save; sleep 10; runpodctl remove pod "$ID" >> "$L/self_stop.log" 2>&1 || runpodctl stop pod "$ID" >> "$L/self_stop.log" 2>&1; }
( sleep $(( ${LIMIT_MIN:-120} * 60 )); selfstop watchdog ) &
( while sleep 120; do save; done ) &
stop_here() { mark "stop_$1"; save; touch $R/STOPPED; selfstop "$1"; sleep infinity; }
mark start
which runpodctl > "$L/runpodctl.txt" 2>&1; nproc > "$L/nproc.txt"; df -h /workspace /root > "$L/df.txt" 2>&1
mkdir -p $W/out $W/work /root/hf/hub/models--Qwen--Qwen3.5-2B/snapshots /root/hf/hub/models--Qwen--Qwen3.5-2B/refs
cp -r $R/code/. $W/
mark copy_code_done
export WORK=$W/work LOCK2_CLIPS=/workspace/s15p31e109-564-lock2/clips PYTHONUNBUFFERED=1 HF_HUB_DISABLE_TELEMETRY=1
python -m pip install -q uv > "$L/pip_uv.log" 2>&1; mark pip_uv_rc_$?
( timeout 1500 bash -c "uv venv -q /root/venv-vllm && VIRTUAL_ENV=/root/venv-vllm uv pip install -q vllm==0.33.0 huggingface_hub peft accelerate pillow"; echo "rc=$?" ) > "$L/pip_vllm.log" 2>&1 &
PIP_VLLM=$!
timeout 1200 bash -c "uv venv -q /root/venv-emb && VIRTUAL_ENV=/root/venv-emb uv pip install -q imageio-ffmpeg==0.8.1 numpy pillow opencv-python-headless" > "$L/pip_cut.log" 2>&1; mark pip_cut_rc_$?
cd $W
# 클립 대조(SHA-256·바이트·길이·크기가 하나라도 어긋나면 멈춤)
timeout 1200 /root/venv-emb/bin/python prep_lock2.py check > "$L/check.log" 2>&1; rc=$?; mark check_rc_$rc; save
[ $rc -ne 0 ] && stop_here check_failed
# 임베딩(EmbeddingGemma-2 지정 판) → 구간
timeout 1200 bash -c "VIRTUAL_ENV=/root/venv-emb uv pip install -q torch==2.11.0 torchvision==0.26.0 --index-url https://download.pytorch.org/whl/cu128 && VIRTUAL_ENV=/root/venv-emb uv pip install -q transformers==5.22.1 sentence-transformers==6.2.0" > "$L/pip_emb.log" 2>&1; mark pip_emb_rc_$?
/root/venv-emb/bin/python -c "import torch, transformers, sentence_transformers, imageio_ffmpeg; print(torch.__version__, transformers.__version__, sentence_transformers.__version__, imageio_ffmpeg.__version__)" > "$L/versions_emb.txt" 2>&1
HF_HOME=/root/hf-emb timeout 1800 /root/venv-emb/bin/python prep_lock2.py emb > "$L/emb.log" 2>&1; rc=$?; mark emb_rc_$rc
[ $rc -ne 0 ] && stop_here emb_failed
/root/venv-emb/bin/python prep_lock2.py segments > "$L/segments.log" 2>&1; mark segments_rc_$?; save
timeout 1200 /root/venv-emb/bin/python prep_lock2.py frames > "$L/frames.log" 2>&1; mark frames_rc_$?
/root/venv-emb/bin/python prep_lock2.py jobs > "$L/jobs.log" 2>&1; rc=$?; mark jobs_rc_$rc; save
[ $rc -ne 0 ] && stop_here jobs_failed
(cd $W/work && tar -cf "$R/frames_rep.tar" frames/448 frames/1280 && tar -cf "$R/emb.tar" emb); mark save_frames_rc_$?; sync
# 판독: 1-바 pod/start.sh와 같은 준비
wait $PIP_VLLM; mark pip_vllm_done
REV=15852e8c16360a2fea060d615a32b45270f8a8fc
cp -rL /workspace/hf-435/hub/models--Qwen--Qwen3.5-2B/snapshots/$REV /root/hf/hub/models--Qwen--Qwen3.5-2B/snapshots/
echo -n $REV > /root/hf/hub/models--Qwen--Qwen3.5-2B/refs/main
mark copy_models_done
export PATH=/root/venv-vllm/bin:$PATH VLLM_USE_FLASHINFER_SAMPLER=0 HF_HOME=/root/hf HF_HUB_DISABLE_TELEMETRY=1 PYTHONUNBUFFERED=1 HF_HUB_OFFLINE=1
nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv > "$L/gpu.txt" 2>&1
uv pip freeze 2>/dev/null | grep -iE "^(torch|transformers|peft|vllm|accelerate)==" > "$L/versions.txt"
timeout 900 python merge_adapter.py --adapter /workspace/s15p31e109-564-lora/out/train_A/ckpt_ep2 --out $W/out/merged_ga > "$L/merge_ga.log" 2>&1; mark merge_ga_rc_$?
(cd $W/out/merged_ga && sha256sum *.safetensors > "$L/merged_sha256.txt" 2>&1)
timeout 3600 python read_seq.py --model $W/out/merged_ga --ds lock2=$W/jobs.json,$W/work/frames --seq lock2:1,lock2:2 --out out/runs --tag p1 > "$L/read_p1.log" 2>&1; mark read_p1_rc_$?; save
rm -rf $W/out/merged_ga
mark DONE
touch $R/DONE
selfstop done
sleep infinity
