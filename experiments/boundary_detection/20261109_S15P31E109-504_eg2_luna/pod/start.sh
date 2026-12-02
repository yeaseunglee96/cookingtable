#!/usr/bin/env bash
# 504: EK100 1초 프레임 EG2 특징 추출. 볼륨의 s15p31e109-504/ 아래에만 쓴다. 자동 삭제. 키·토큰은 다루지 않는다.
set -u
R=${R_DIR:-/workspace/s15p31e109-504}
L=$R/logs; O=$R/out; mkdir -p "$L" "$O"; rm -f "$L/timings.tsv"
T=$L/timings.tsv
W=/root/run/504
mark() { echo -e "$(date -u +%s)\t$1" >> "$T"; echo "[$(date -u +%FT%TZ)] $1"; sync; }
ID=$(tr "\0" "\n" < /proc/1/environ | sed -n "s/^RUNPOD_POD_ID=//p")
selfstop() { mark "self_stop_$1"; sync; sleep 10; runpodctl remove pod "$ID" >> "$L/self_stop.log" 2>&1 || runpodctl stop pod "$ID" >> "$L/self_stop.log" 2>&1; }
( sleep $(( ${LIMIT_MIN:-90} * 60 )); selfstop watchdog ) &
mark start
mkdir -p $W/frames
tar -xf /workspace/s15p31e109-ek2b/ek_frames.tar -C $W/frames/
mark copy_frames_done
timeout 1200 bash -c "python -m pip install -q uv && uv venv -q /root/venv-eg && VIRTUAL_ENV=/root/venv-eg uv pip install -q 'sentence-transformers[image]>=6' 'transformers>=5' pillow torch"  > "$L/pip_eg.log" 2>&1
mark pip_rc_$?
export HF_HOME=/root/hf HF_HUB_DISABLE_TELEMETRY=1 PYTHONUNBUFFERED=1
timeout 3600 /root/venv-eg/bin/python $R/code/embed_eg2.py --frames $W/frames --out $O > "$L/embed.log" 2>&1
mark embed_rc_$?
sync
mark DONE
touch $R/DONE
selfstop done
sleep infinity
