#!/usr/bin/env bash
# 마디 1-잠-1: 잠근 클립 35개를 볼륨 원본에서 다시 자르고, 구간을 나누고, 세 방식(base, ga, now)으로 판독한다(PREREG.md 6-2절 단계 3~7).
# 볼륨의 s15p31e109-564-locked/ 아래에만 쓴다. 원본(s15p31e109-559-ai300/sources), 기본 모델(hf-435), 어댑터 둘, now 코드(s15p31e109-ek2b/code)는 읽기만.
# 끝나거나 LIMIT_MIN분(기본 150)이 지나면 스스로 삭제한다. 키·토큰은 다루지 않는다(임베딩 모델은 공개 저장소에서 판을 고정해 받는다).
set -u
R=/workspace/s15p31e109-564-locked
L=$R/logs; O=$R/out; mkdir -p "$L" "$O"; rm -f "$L/timings.tsv" "$R/DONE"
T=$L/timings.tsv
W=/root/run/locked
mark() { echo -e "$(date -u +%s)\t$1" >> "$T"; echo "[$(date -u +%FT%TZ)] $1"; sync; }
ID=$(tr "\0" "\n" < /proc/1/environ | sed -n "s/^RUNPOD_POD_ID=//p")
save() {
  mkdir -p "$O"
  (cd $W/out 2>/dev/null && tar --exclude='merged*' -cf - . | tar -xf - -C "$O")
  for f in segments.json jobs.json now_manifest.json; do [ -f $W/$f ] && cp $W/$f "$O/"; done
  [ -f $W/work/cut_check.json ] && cp $W/work/cut_check.json "$O/"
  sync
}
save_frames() { # 구간 대표 사진(448·1280)과 now용 1초 사진을 볼륨에 둔다(PC는 448·1280만 받는다)
  (cd $W/work && tar -cf "$R/frames_rep.tar" frames/448 frames/1280 && tar -cf "$R/frames1s.tar" frames1s && tar -cf "$R/emb.tar" emb); mark save_frames_rc_$?; sync
}
selfstop() { mark "self_stop_$1"; save; sleep 10; runpodctl remove pod "$ID" >> "$L/self_stop.log" 2>&1 || runpodctl stop pod "$ID" >> "$L/self_stop.log" 2>&1; }
( sleep $(( ${LIMIT_MIN:-150} * 60 )); selfstop watchdog ) &
stop_here() { mark "stop_$1"; save; touch $R/STOPPED; selfstop "$1"; sleep infinity; }
mark start
which runpodctl > "$L/runpodctl.txt" 2>&1; nproc > "$L/nproc.txt"
mkdir -p $W/out $W/work /root/hf/hub/models--Qwen--Qwen3.5-2B/snapshots /root/hf/hub/models--Qwen--Qwen3.5-2B/refs
cp -r $R/code/. $W/
cp -r /workspace/s15p31e109-ek2b/code/c435 $W/c435
mark copy_code_done
export WORK=$W/work SOURCES=/workspace/s15p31e109-559-ai300/sources PYTHONUNBUFFERED=1 HF_HUB_DISABLE_TELEMETRY=1
python -m pip install -q uv > "$L/pip_uv.log" 2>&1; mark pip_uv_rc_$?
# 판독용 vLLM 환경은 자르는 동안 따로 설치한다
( timeout 1500 bash -c "uv venv -q /root/venv-vllm && VIRTUAL_ENV=/root/venv-vllm uv pip install -q vllm==0.33.0 huggingface_hub peft accelerate pillow"; echo "rc=$?" ) > "$L/pip_vllm.log" 2>&1 &
PIP_VLLM=$!
timeout 1200 bash -c "uv venv -q /root/venv-emb && VIRTUAL_ENV=/root/venv-emb uv pip install -q imageio-ffmpeg==0.8.1 numpy pillow opencv-python-headless" > "$L/pip_cut.log" 2>&1; mark pip_cut_rc_$?
cd $W
# 단계 3: 다시 자르기와 확인(길이·크기가 어긋나면 멈춤)
CUT_JOBS=${CUT_JOBS:-6} timeout 4200 /root/venv-emb/bin/python prep_locked.py cut > "$L/cut.log" 2>&1; rc=$?; mark cut_rc_$rc; save
[ $rc -ne 0 ] && stop_here cut_failed
# 단계 4: 임베딩(EmbeddingGemma-2 지정 판) → 구간
timeout 1200 bash -c "VIRTUAL_ENV=/root/venv-emb uv pip install -q torch==2.11.0 torchvision==0.26.0 --index-url https://download.pytorch.org/whl/cu128 && VIRTUAL_ENV=/root/venv-emb uv pip install -q transformers==5.22.1 sentence-transformers==6.2.0" > "$L/pip_emb.log" 2>&1; mark pip_emb_rc_$?
/root/venv-emb/bin/python -c "import torch, transformers, sentence_transformers, imageio_ffmpeg; print(torch.__version__, transformers.__version__, sentence_transformers.__version__, imageio_ffmpeg.__version__)" > "$L/versions_emb.txt" 2>&1
HF_HOME=/root/hf-emb timeout 1800 /root/venv-emb/bin/python prep_locked.py emb > "$L/emb.log" 2>&1; rc=$?; mark emb_rc_$rc
[ $rc -ne 0 ] && stop_here emb_failed
/root/venv-emb/bin/python prep_locked.py segments > "$L/segments.log" 2>&1; mark segments_rc_$?; save
# 단계 5: 사진과 작업 목록
timeout 1200 /root/venv-emb/bin/python prep_locked.py frames > "$L/frames.log" 2>&1; mark frames_rc_$?
timeout 1200 /root/venv-emb/bin/python prep_locked.py frames1s > "$L/frames1s.log" 2>&1; mark frames1s_rc_$?
/root/venv-emb/bin/python prep_locked.py jobs > "$L/jobs.log" 2>&1; rc=$?; mark jobs_rc_$rc; save
[ $rc -ne 0 ] && stop_here jobs_failed
save_frames
# 단계 6: 판독 base → ga → now
wait $PIP_VLLM; mark pip_vllm_done
REV=15852e8c16360a2fea060d615a32b45270f8a8fc
cp -rL /workspace/hf-435/hub/models--Qwen--Qwen3.5-2B/snapshots/$REV /root/hf/hub/models--Qwen--Qwen3.5-2B/snapshots/
echo -n $REV > /root/hf/hub/models--Qwen--Qwen3.5-2B/refs/main
cp -r /workspace/s15p31e109-ektrain3/out/train_t4/ckpt_ep4 /root/t4ep4
mark copy_models_done
export PATH=/root/venv-vllm/bin:$PATH VLLM_USE_FLASHINFER_SAMPLER=0 HF_HOME=/root/hf HF_HUB_OFFLINE=1
ln -sfn $W/work/frames $W/frames
nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv > "$L/gpu.txt" 2>&1
uv pip freeze 2>/dev/null | grep -iE "^(torch|transformers|peft|vllm|accelerate)==" > "$L/versions.txt"
read_arm() { # 이름, 모델, 판(없으면 빈 값). 목록 만들기(448픽셀 최대 25장) 뒤 1280픽셀(원래 크기) 1장으로 목록에서 고르기. 자유 답은 돌리지 않는다.
  local a=(--model "$2" --free "" --pick 1280 --out "out/read_$1")
  [ -n "${3:-}" ] && a+=(--revision "$3")
  timeout 1500 python read_vllm.py "${a[@]}" > "$L/read_$1.log" 2>&1; mark "read_$1_rc_$?"; save
}
read_arm base Qwen/Qwen3.5-2B $REV
timeout 900 python merge_adapter.py --adapter /workspace/s15p31e109-564-lora/out/train_A/ckpt_ep2 --out $W/out/merged_ga > "$L/merge_ga.log" 2>&1; mark merge_ga_rc_$?
read_arm ga $W/out/merged_ga
rm -rf $W/out/merged_ga
echo '{"now": {"model": "lora", "every": 3}}' > arms_now.json
FRAMES_DIR=$W/work/frames1s FRAMES_MANIFEST=$W/now_manifest.json timeout 1500 python read_ek.py --quant fp8 --lora /root/t4ep4 --manifest now_manifest.json --arms arms_now.json --out out/read_now > "$L/read_now.log" 2>&1; mark read_now_rc_$?
save
mark DONE
touch $R/DONE
selfstop done
sleep infinity
