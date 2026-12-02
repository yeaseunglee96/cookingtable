#!/usr/bin/env bash
# 마디 1-카 두 번째 포드: 첫 포드(zzo0nwinrgsriy)가 AV1 영상의 대표 사진을 OpenCV로 못 읽어 멈춘 곳부터 잇는다.
# 첫 포드가 볼륨에 남긴 구간·작업 목록(out/)과 일부 대표 사진(frames_rep.tar)을 그대로 쓰고, 고친 prep_holdout.py frames로 나머지 사진을 뽑은 뒤
# start.sh와 같은 합친 2B 판독(시험 → 본 판독)을 한다. '지금' 판독은 첫 포드에서 끝나 볼륨 out/read_now/에 있으므로 다시 하지 않는다.
# 끝나거나 LIMIT_MIN분(기본 100)이 지나면 스스로 삭제한다. 키·토큰은 다루지 않는다.
set -u
R=/workspace/s15p31e109-697-holdout
L=$R/logs2; O=$R/out; mkdir -p "$L" "$O"; rm -f "$R/DONE2"
T=$L/timings.tsv
W=/root/run/holdout
mark() { echo -e "$(date -u +%s)\t$1" >> "$T"; echo "[$(date -u +%FT%TZ)] $1"; sync; }
ID=$(tr "\0" "\n" < /proc/1/environ | sed -n "s/^RUNPOD_POD_ID=//p")
save() { mkdir -p "$O"; (cd $W/out 2>/dev/null && tar -cf - . | tar -xf - -C "$O"); [ -f $W/work/frames_fallback.json ] && cp $W/work/frames_fallback.json "$O/"; sync; }
selfstop() { mark "self_stop_$1"; save; sleep 10; runpodctl remove pod "$ID" >> "$L/self_stop.log" 2>&1 || runpodctl stop pod "$ID" >> "$L/self_stop.log" 2>&1; }
( sleep $(( ${LIMIT_MIN:-100} * 60 )); selfstop watchdog ) &
( while sleep 120; do save; done ) &
stop_here() { mark "stop_$1"; save; touch $R/STOPPED2; selfstop "$1"; sleep infinity; }
mark start
mkdir -p $W/out $W/work
cp -r $R/code/. $W/
for f in selection.json segments.json jobs.json now_manifest.json; do cp $O/$f $W/work/$f; done
tar --no-same-owner -xf $R/frames_rep.tar -C $W/work/
mark restore_done
export WORK=$W/work VIDEOS=$R/videos PYTHONUNBUFFERED=1 HF_HUB_DISABLE_TELEMETRY=1
python -m pip install -q uv > "$L/pip_uv.log" 2>&1; mark pip_uv_rc_$?
( timeout 1500 bash -c "uv venv -q /root/venv-vllm && VIRTUAL_ENV=/root/venv-vllm uv pip install -q vllm==0.33.0 huggingface_hub pillow"; echo "rc=$?" ) > "$L/pip_vllm.log" 2>&1 &
PIP_VLLM=$!
timeout 1200 bash -c "uv venv -q /root/venv-emb && VIRTUAL_ENV=/root/venv-emb uv pip install -q imageio-ffmpeg==0.8.1 numpy pillow opencv-python-headless" > "$L/pip_cut.log" 2>&1; mark pip_cut_rc_$?
cd $W
timeout 1800 /root/venv-emb/bin/python prep_holdout.py frames > "$L/frames.log" 2>&1; rc=$?; mark frames_rc_$rc
# 모든 구간의 대표 사진이 있는지 확인(없으면 멈춤)
/root/venv-emb/bin/python -c "
import json,pathlib,sys
J=json.load(open('$W/work/jobs.json'))['jobs']; miss=[j for j in J if not pathlib.Path('$W/work/frames/1280/%s/%05d.jpg'%(j['clip'],j['t'])).exists()]
print('구간',len(J),'사진 없음',len(miss)); sys.exit(1 if miss else 0)" > "$L/frames_check.log" 2>&1; rc=$?; mark frames_check_rc_$rc
[ $rc -ne 0 ] && stop_here frames_missing
(cd $W/work && tar -cf "$R/frames_rep.tar" frames/1280); mark save_frames_rc_$?
wait $PIP_VLLM; mark pip_vllm_done
M=/root/model; cp -r /workspace/s15p31e109-serving/models/ingr_trainA_ep2_merged $M
(cd $M && sha256sum model.safetensors > "$L/model_sha256.txt" 2>&1)
mark copy_models_done
export PATH=/root/venv-vllm/bin:$PATH VLLM_USE_FLASHINFER_SAMPLER=0 HF_HOME=/root/hf HF_HUB_OFFLINE=1
nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv > "$L/gpu.txt" 2>&1
uv pip freeze 2>/dev/null | grep -iE "^(torch|transformers|vllm)==" > "$L/versions.txt"
rm -rf $W/out/test
timeout 900 python read_holdout.py --model $M --jobs $W/work/jobs.json --frames $W/work/frames --out out/test --limit 2 > "$L/read_test.log" 2>&1; mark read_test_rc_$?; save
if python -c "import json,sys; r=json.load(open('out/test/run.json')); sys.exit(1 if r.get('prefix_mismatch') else 0)"; then
  timeout 5400 python read_holdout.py --model $M --jobs $W/work/jobs.json --frames $W/work/frames --out out/main > "$L/read_main.log" 2>&1; mark read_main_rc_$?; save
else
  mark test_prefix_mismatch_skip_main
fi
mark DONE
touch $R/DONE2
selfstop done
sleep infinity
