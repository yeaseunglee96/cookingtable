# start_a.sh·start_b.sh가 같이 쓰는 틀(1-카 pod/start.sh의 저장·스스로 삭제 틀과 같다). 키·토큰은 다루지 않는다.
R=/workspace/s15p31e109-701-apifree
ID=$(tr "\0" "\n" < /proc/1/environ | sed -n "s/^RUNPOD_POD_ID=//p")
mkdir -p "$L"; T=$L/timings.tsv
mark() { echo -e "$(date -u +%s)\t$1" >> "$T"; echo "[$(date -u +%FT%TZ)] $1"; sync; }
save() { mkdir -p "$R/$OUTN"; (cd /root/$OUTN 2>/dev/null && tar -cf - . | tar -xf - -C "$R/$OUTN"); sync; }
selfstop() { mark "self_stop_$1"; save; sleep 10; runpodctl remove pod "$ID" >> "$L/self_stop.log" 2>&1 || runpodctl stop pod "$ID" >> "$L/self_stop.log" 2>&1; }
( sleep $(( ${LIMIT_MIN:-120} * 60 )); selfstop watchdog ) &
( while sleep 60; do save; done ) &
( while sleep 5; do nvidia-smi --query-gpu=memory.used,utilization.gpu --format=csv,noheader >> "$L/gpu_mem.log" 2>/dev/null; done ) &
nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv > "$L/gpu.txt" 2>&1
nproc > "$L/nproc.txt"; which runpodctl > "$L/runpodctl.txt" 2>&1
# 입력 사진: 먼저 뜬 포드가 만든다(prep_lock 디렉터리를 먼저 만든 쪽). 다른 포드는 FRAMES_DONE을 기다렸다가 받는다.
frames() {  # $1 = 사진을 만들 파이썬(imageio-ffmpeg·pillow가 있는 것)
  if mkdir $R/prep_lock 2>/dev/null; then
    mark prep_start
    timeout 2400 $1 /root/code/prep_frames.py /workspace/s15p31e109-697-holdout/videos /root/code/selection.json /root/data > "$L/prep.log" 2>&1; rc=$?; mark prep_rc_$rc
    [ $rc -ne 0 ] && return 1
    (cd /root/data && tar -cf $R/data.tar .) && touch $R/FRAMES_DONE; mark frames_saved_rc_$?
  else
    for i in $(seq 1 1800); do [ -f $R/FRAMES_DONE ] && break; sleep 2; done
    [ -f $R/FRAMES_DONE ] || return 1
    tar -xf $R/data.tar -C /root/data; mark frames_from_volume
  fi
}
