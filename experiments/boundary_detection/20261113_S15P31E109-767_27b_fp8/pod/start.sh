#!/usr/bin/env bash
# 마디 4-25(S15P31E109-767) 포드. 759 pod/start.sh를 바탕으로, 8비트(FP8)로 띄우는 부분과 48GB급 메모리 설정만 바꿨다.
# MODE=s1 : 1초 간격 23편(759 manifest 순서).
# MODE=s3 : 3초 간격 23편(731과 같은 입력 = 701 data.tar, max_tokens 16000) → 시간이 남으면 1초 간격 23편을 "거꾸로" 순서로
#           (포드 s1이 150분 안에 못 끝낸 뒤쪽 영상을 채우기 위해. 두 포드 모두 한 편씩 처리하므로 편별 시간은 그대로 잰 값이다).
# MODE=both : 48GB급 재고가 20분 넘게 없을 때 A100 80GB 한 대에서 1초 → 3초(메모리 비율을 48GB급과 같은 양으로 낮춤).
# 읽기만: 27B(hf-435), 731 어댑터, 23편 원본 영상(697-holdout), 701 코드·data.tar. 쓰기: 볼륨 s15p31e109-767-27b-fp8/ 아래만.
# 순서: 어댑터 SHA-256 대조 → 설치·사진 준비(동시) → CPU 합치기(725 merge_stream.py) → (가) vLLM --quantization fp8(올리면서 8비트로)
#       → 실패하면 (나) quant_fp8_stream.py로 미리 FP8 파일을 만들어 띄움 → 23편 → 저장 → DONE → 스스로 삭제. LIMIT_MIN분 지나면 지킴이가 저장 후 삭제.
set -u
MODE=${MODE:-s1}
R=/workspace/s15p31e109-767-27b-fp8
L=$R/logs_$MODE; mkdir -p "$L" "$R/out_$MODE"; T=$L/timings.tsv
ID=$(tr "\0" "\n" < /proc/1/environ | sed -n "s/^RUNPOD_POD_ID=//p")
T0=$(date +%s)
mark() { echo -e "$(date -u +%s)\t$1" >> "$T"; echo "[$(date -u +%FT%TZ)] $1"; sync; }
save() { for d in out_1s out_3s out_1s_rev; do [ -d /root/$d ] && (mkdir -p "$R/out_$MODE/$d"; cd /root/$d && tar -cf - . | tar -xf - -C "$R/out_$MODE/$d"); done
         for f in manifest.json check_vs_701.json; do [ -f /root/data1s/$f ] && cp /root/data1s/$f "$R/out_$MODE/data1s_$f"; done
         cp /root/vllm.log "$L/vllm.log" 2>/dev/null; cp /root/gpu_mem.csv "$L/gpu_mem.csv" 2>/dev/null; sync; }
selfstop() { mark "self_stop_$1"; save; sleep 10; runpodctl remove pod "$ID" >> "$L/self_stop.log" 2>&1 || runpodctl stop pod "$ID" >> "$L/self_stop.log" 2>&1; }
( sleep $(( ${LIMIT_MIN:-150} * 60 )); selfstop watchdog ) &
( while sleep 60; do save; done ) &
nvidia-smi --query-gpu=timestamp,memory.used,memory.total,utilization.gpu --format=csv,noheader -lms 2000 > /root/gpu_mem.csv 2>&1 &
mark "start_mode_$MODE"
nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv > "$L/gpu.txt" 2>&1; free -g > "$L/ram.txt"; nproc > "$L/nproc.txt"; df -h /root > "$L/df0.txt"
W=/root/code; mkdir -p $W
cp -r /workspace/s15p31e109-701-apifree/code/. $W/; cp -r $R/code/. $W/
sha256sum $W/app_flow.py $W/run_pod.py $W/prep_frames.py $W/app_prompts/* $W/prep1s.py $W/run1s.py $W/merge_stream.py $W/quant_fp8_stream.py $W/start.sh > "$L/code_sha256.txt"
A=/workspace/s15p31e109-731-27b-grouping/out/train/adapter
B=/workspace/hf-435/hub/models--Qwen--Qwen3.5-27B/snapshots/fc05daec18b0a78c049392ed2e771dde82bdf654
EXP=9b5c4c5089c86b9d31b91408742a4da5d5fc2de09d26df2738925f7708049a91
GOT=$(sha256sum $A/adapter_model.safetensors 2>/dev/null | cut -d" " -f1)
echo "$GOT  adapter_model.safetensors" > "$L/adapter_sha256.txt"
[ "$GOT" = "$EXP" ] || { mark adapter_sha_mismatch; selfstop adapter_sha_mismatch; sleep infinity; }
mark adapter_sha_ok
python -m pip install -q uv imageio-ffmpeg pillow > "$L/pip_sys.log" 2>&1; mark pip_sys_rc_$?
( timeout 1500 bash -c "uv venv -q /root/venv && VIRTUAL_ENV=/root/venv uv pip install -q vllm==0.33.0 pillow"; echo "rc=$?";
  timeout 600 bash -c "VIRTUAL_ENV=/root/venv uv pip install -q flash-linear-attention"; echo "fla_rc=$?" ) > "$L/pip.log" 2>&1 &
PV=$!
# 사진: 1초는 759와 같은 방법으로 포드에서 뽑고, 3초는 731 입력(701 data.tar)을 그대로 푼다.
( mkdir -p /root/videos && cp /workspace/s15p31e109-697-holdout/videos/*.mp4 /root/videos/ && echo copy_rc=$? &&
  python $W/prep1s.py /root/videos $W/selection.json /root/data1s $W/manifest701.json; echo "prep_rc=$?" ) > "$L/prep.log" 2>&1 &
PP=$!
if [ "$MODE" != s1 ]; then mkdir -p /root/data3s && tar --no-same-owner -xf /workspace/s15p31e109-701-apifree/data.tar -C /root/data3s; mark data3s_rc_$?; fi
# 합치기는 CPU에서(GPU 48GB에는 bf16 27B 약 54GB가 다 올라가지 않는다). 기본 무게는 볼륨에서 바로 읽는다.
wait $PV; mark pip_done
grep -q "^rc=0" "$L/pip.log" || { selfstop pip_failed; sleep infinity; }
export PATH=/root/venv/bin:$PATH VLLM_USE_FLASHINFER_SAMPLER=0 HF_HUB_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1 PYTHONUNBUFFERED=1 HF_HOME=/root/hf
VIRTUAL_ENV=/root/venv uv pip freeze 2>/dev/null | grep -iE "^(torch|transformers|vllm|safetensors|flash-linear-attention)==" > "$L/versions.txt"
/root/venv/bin/python $W/merge_stream.py $B $A /root/merged > "$L/merge.log" 2>&1; mark merge_rc_$?
grep -q merged_tensors "$L/merge.log" || { selfstop merge_failed; sleep infinity; }
df -h /root > "$L/df1.txt"
wait $PP; mark prep_done; grep -q "^prep_rc=0" "$L/prep.log" || { selfstop prep_failed; sleep infinity; }
rm -rf /root/videos
# 48GB급 흉내: 80GB급을 잡았으면 메모리 비율을 48GB급(49,140MiB)에서 같은 비율이 되도록 낮춘다(711 방식, KV 캐시 몫을 48GB급과 같게 묶음).
TOT=$(nvidia-smi --query-gpu=memory.total --format=csv,noheader,nounits | head -1)
scale() { python -c "t=$TOT; u=$1; print(round(u*49140/t,4) if t>60000 else u)"; }
OK=0; WAY=""
serve() {   # $1 모델 폴더, $2 양자화 인자, $3 이름
  for o in "0.9 131072" "0.95 131072" "0.95 114688"; do   # 114688 = 759에서 가장 긴 요청(219초 영상 판독 입력 81,552 + max_tokens 32,000 = 113,552)이 들어가는 최소 단계
    set -- "$1" "$2" "$3" $o; U=$(scale $4); LEN=$5
    C="vllm serve $1 --served-model-name q27 --port 8100 --max-model-len $LEN --limit-mm-per-prompt {\"image\":40} --gpu-memory-utilization $U --seed 0 --max-num-seqs 32 --generation-config vllm $2"
    echo "$3 | $C" >> "$L/cmd_q27.txt"; echo "===== $3 $C" >> /root/vllm.log
    vllm serve $1 --served-model-name q27 --port 8100 --max-model-len $LEN --limit-mm-per-prompt '{"image":40}' --gpu-memory-utilization $U --seed 0 --max-num-seqs 32 --generation-config vllm $2 >> /root/vllm.log 2>&1 &
    VP=$!
    for i in $(seq 1 900); do curl -sf localhost:8100/health >/dev/null && { OK=1; break; }; kill -0 $VP 2>/dev/null || break; sleep 2; done
    [ $OK = 1 ] && { WAY="$3"; echo "way=$3 util=$U max_model_len=$LEN" > "$L/opts.txt"; return 0; }
    kill $VP 2>/dev/null; sleep 3; pkill -f "vllm serve"; sleep 10
  done
  return 1
}
serve /root/merged "--quantization fp8" online_fp8 || {
  mark online_fp8_failed; save
  /root/venv/bin/python $W/quant_fp8_stream.py /root/merged /root/fp8 > "$L/quant.log" 2>&1; mark quant_rc_$?
  grep -q quantized_tensors "$L/quant.log" || { selfstop quant_failed; sleep infinity; }
  rm -rf /root/merged; du -sh /root/fp8 > "$L/fp8_size.txt"
  serve /root/fp8 "" saved_fp8_block128 || { mark serve_failed; selfstop serve_failed; sleep infinity; }
}
mark "q27_ready_$WAY"; sleep 20; nvidia-smi --query-gpu=memory.used --format=csv,noheader > "$L/mem_after_load.txt"
grep -iE "model weights|KV cache|maximum concurrency|Loading weights took|GiB" /root/vllm.log | tail -20 > "$L/vllm_mem_lines.txt"
if [ "$MODE" = s1 ]; then
  python $W/run1s.py --data /root/data1s --out /root/out_1s --max-tokens 32000 > "$L/run_1s.log" 2>&1; mark run1s_rc_$?
elif [ "$MODE" = both ]; then   # 48GB급 재고가 없어 A100 80GB 한 대(메모리 비율로 48GB급 흉내)에서 둘 다: 1초 → 3초
  python $W/run1s.py --data /root/data1s --out /root/out_1s --max-tokens 32000 > "$L/run_1s.log" 2>&1; mark run1s_rc_$?; save
  python $W/run1s.py --data /root/data3s --out /root/out_3s --max-tokens 16000 > "$L/run_3s.log" 2>&1; mark run3s_rc_$?
else
  python $W/run1s.py --data /root/data3s --out /root/out_3s --max-tokens 16000 > "$L/run_3s.log" 2>&1; mark run3s_rc_$?; save
  # 1초 간격을 거꾸로 순서로(같은 사진, manifest의 영상 순서만 뒤집음)
  mkdir -p /root/data1s_rev && ln -sfn /root/data1s/frames /root/data1s_rev/frames
  python -c "import json;m=json.load(open('/root/data1s/manifest.json'));m['videos']=dict(reversed(list(m['videos'].items())));json.dump(m,open('/root/data1s_rev/manifest.json','w'))"
  python $W/run1s.py --data /root/data1s_rev --out /root/out_1s_rev --max-tokens 32000 > "$L/run_1s_rev.log" 2>&1; mark run1s_rev_rc_$?
fi
save; touch $R/DONE_$MODE; mark DONE
selfstop done
sleep infinity
