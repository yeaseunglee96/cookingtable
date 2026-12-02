#!/usr/bin/env bash
# 마디 1-카: 사람 라벨 영상 23편을 구간으로 나누고(1-잠-1과 같은 식), 2B로 기준 방식·후보 선택지(합친 2B)와 '지금'(2B 서빙 후보 t4ep4 FP8)을 판독한다.
# 볼륨의 s15p31e109-697-holdout/ 아래에만 쓴다. 영상·모델·어댑터·c435 코드는 읽기만.
# 1-잠-1 pod/start.sh(볼륨 s15p31e109-564-locked/code/start.sh)의 준비·저장·스스로 삭제 틀을 그대로 쓴다. 키·토큰은 다루지 않는다.
# 끝나거나 LIMIT_MIN분(기본 150)이 지나면 스스로 삭제한다.
set -u
R=/workspace/s15p31e109-697-holdout
L=$R/logs; O=$R/out; mkdir -p "$L" "$O"; rm -f "$L/timings.tsv" "$R/DONE"
T=$L/timings.tsv
W=/root/run/holdout
mark() { echo -e "$(date -u +%s)\t$1" >> "$T"; echo "[$(date -u +%FT%TZ)] $1"; sync; }
ID=$(tr "\0" "\n" < /proc/1/environ | sed -n "s/^RUNPOD_POD_ID=//p")
save() {
  mkdir -p "$O"
  (cd $W/out 2>/dev/null && tar -cf - . | tar -xf - -C "$O")
  for f in selection.json segments.json jobs.json now_manifest.json; do [ -f $W/work/$f ] && cp $W/work/$f "$O/"; done
  sync
}
save_frames() { (cd $W/work && tar -cf "$R/frames_rep.tar" frames/1280 && tar -cf "$R/frames1s.tar" frames1s && tar -cf "$R/emb.tar" emb); mark save_frames_rc_$?; sync; }
selfstop() { mark "self_stop_$1"; save; sleep 10; runpodctl remove pod "$ID" >> "$L/self_stop.log" 2>&1 || runpodctl stop pod "$ID" >> "$L/self_stop.log" 2>&1; }
( sleep $(( ${LIMIT_MIN:-150} * 60 )); selfstop watchdog ) &
( while sleep 120; do save; done ) &
stop_here() { mark "stop_$1"; save; touch $R/STOPPED; selfstop "$1"; sleep infinity; }
mark start
which runpodctl > "$L/runpodctl.txt" 2>&1; nproc > "$L/nproc.txt"
mkdir -p $W/out $W/work /root/hf/hub/models--Qwen--Qwen3.5-2B/snapshots /root/hf/hub/models--Qwen--Qwen3.5-2B/refs
cp -r $R/code/. $W/
cp -r /workspace/s15p31e109-ek2b/code/c435 $W/c435
mark copy_code_done
export WORK=$W/work VIDEOS=$R/videos PYTHONUNBUFFERED=1 HF_HUB_DISABLE_TELEMETRY=1
python -m pip install -q uv > "$L/pip_uv.log" 2>&1; mark pip_uv_rc_$?
( timeout 1500 bash -c "uv venv -q /root/venv-vllm && VIRTUAL_ENV=/root/venv-vllm uv pip install -q vllm==0.33.0 huggingface_hub peft accelerate pillow"; echo "rc=$?" ) > "$L/pip_vllm.log" 2>&1 &
PIP_VLLM=$!
timeout 1200 bash -c "uv venv -q /root/venv-emb && VIRTUAL_ENV=/root/venv-emb uv pip install -q imageio-ffmpeg==0.8.1 numpy pillow opencv-python-headless" > "$L/pip_cut.log" 2>&1; mark pip_cut_rc_$?
cd $W
/root/venv-emb/bin/python prep_holdout.py probe > "$L/probe.log" 2>&1; rc=$?; mark probe_rc_$rc; save
[ $rc -ne 0 ] && stop_here probe_failed
timeout 1200 bash -c "VIRTUAL_ENV=/root/venv-emb uv pip install -q torch==2.11.0 torchvision==0.26.0 --index-url https://download.pytorch.org/whl/cu128 && VIRTUAL_ENV=/root/venv-emb uv pip install -q transformers==5.22.1 sentence-transformers==6.2.0" > "$L/pip_emb.log" 2>&1; mark pip_emb_rc_$?
/root/venv-emb/bin/python -c "import torch, transformers, sentence_transformers, imageio_ffmpeg; print(torch.__version__, transformers.__version__, sentence_transformers.__version__, imageio_ffmpeg.__version__)" > "$L/versions_emb.txt" 2>&1
HF_HOME=/root/hf-emb timeout 2400 /root/venv-emb/bin/python prep_holdout.py emb > "$L/emb.log" 2>&1; rc=$?; mark emb_rc_$rc
[ $rc -ne 0 ] && stop_here emb_failed
/root/venv-emb/bin/python prep_holdout.py segments > "$L/segments.log" 2>&1; mark segments_rc_$?; save
timeout 1800 /root/venv-emb/bin/python prep_holdout.py frames > "$L/frames.log" 2>&1; mark frames_rc_$?
timeout 1800 /root/venv-emb/bin/python prep_holdout.py frames1s > "$L/frames1s.log" 2>&1; mark frames1s_rc_$?
/root/venv-emb/bin/python prep_holdout.py jobs > "$L/jobs.log" 2>&1; rc=$?; mark jobs_rc_$rc; save
[ $rc -ne 0 ] && stop_here jobs_failed
save_frames
wait $PIP_VLLM; mark pip_vllm_done
REV=15852e8c16360a2fea060d615a32b45270f8a8fc
cp -rL /workspace/hf-435/hub/models--Qwen--Qwen3.5-2B/snapshots/$REV /root/hf/hub/models--Qwen--Qwen3.5-2B/snapshots/
echo -n $REV > /root/hf/hub/models--Qwen--Qwen3.5-2B/refs/main
cp -r /workspace/s15p31e109-ektrain3/out/train_t4/ckpt_ep4 /root/t4ep4
M=/root/model; cp -r /workspace/s15p31e109-serving/models/ingr_trainA_ep2_merged $M
(cd $M && sha256sum model.safetensors > "$L/model_sha256.txt" 2>&1)
mark copy_models_done
export PATH=/root/venv-vllm/bin:$PATH VLLM_USE_FLASHINFER_SAMPLER=0 HF_HOME=/root/hf HF_HUB_OFFLINE=1
nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv > "$L/gpu.txt" 2>&1
uv pip freeze 2>/dev/null | grep -iE "^(torch|transformers|peft|vllm|accelerate)==" > "$L/versions.txt"
# 단계 1: 합친 2B로 기준 방식(자유 답 → 목록 → 고르기)과 후보 선택지(고르기 확률). 시험(영상마다 앞 2구간) 뒤 본 판독
timeout 900 python read_holdout.py --model $M --jobs $W/work/jobs.json --frames $W/work/frames --out out/test --limit 2 > "$L/read_test.log" 2>&1; mark read_test_rc_$?; save
if python -c "import json,sys; r=json.load(open('out/test/run.json')); sys.exit(1 if r.get('prefix_mismatch') else 0)"; then
  timeout 5400 python read_holdout.py --model $M --jobs $W/work/jobs.json --frames $W/work/frames --out out/main > "$L/read_main.log" 2>&1; mark read_main_rc_$?; save
else
  mark test_prefix_mismatch_skip_main
fi
# 단계 2: '지금' = 2B 서빙 후보(기본 2B + LoRA t4ep4, vLLM FP8), 1초 사진 448 8장 묶음 3초마다, 창을 하나씩
echo '{"now": {"model": "lora", "every": 3}}' > arms_now.json
FRAMES_DIR=$W/work/frames1s FRAMES_MANIFEST=$W/work/now_manifest.json timeout 2400 python read_now.py --quant fp8 --lora /root/t4ep4 --manifest $W/work/now_manifest.json --arms arms_now.json --out out/read_now > "$L/read_now.log" 2>&1; mark read_now_rc_$?
save
mark DONE
touch $R/DONE
selfstop done
sleep infinity
