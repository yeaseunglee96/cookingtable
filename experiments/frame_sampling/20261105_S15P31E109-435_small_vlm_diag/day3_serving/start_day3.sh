#!/usr/bin/env bash
# S15P31E109-435 3일차 Pod 시작 스크립트. ROLE=serve(카드별 서빙 비교) 또는 ROLE=pool(검증 풀 판독), CARD=결과 폴더 이름.
# 볼륨의 s15p31e109-435/day3/ 아래에만 쓴다. 끝나거나 LIMIT_MIN분이 지나면 스스로 삭제(실패 시 정지). 키·토큰은 다루지 않는다.
set -u
R=/workspace/s15p31e109-435
D=$R/day3
L=$D/logs_$CARD; O=$D/out_$CARD; mkdir -p "$L" "$O"
T=$L/timings.tsv
W=/root/run/s15/day3/w     # vlm_read.py가 parents[3]을 바로 계산하므로 깊이 3 이상
Q=/root/q
mark() { echo -e "$(date -u +%s)\t$1" >> "$T"; echo "[$(date -u +%FT%TZ)] $1"; sync; }
ID=$(tr "\0" "\n" < /proc/1/environ | sed -n "s/^RUNPOD_POD_ID=//p")
save() { cp -r $W/out/. "$O/" 2>/dev/null; sync; }
selfstop() { mark "self_stop_$1"; save; sleep 10; runpodctl remove pod "$ID" >> "$L/self_stop.log" 2>&1 || runpodctl stop pod "$ID" >> "$L/self_stop.log" 2>&1; }
( sleep $(( ${LIMIT_MIN:-40} * 60 )); selfstop watchdog ) &
mark start_${ROLE}_$(date -u +%H%M)
nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv > "$L/gpu.txt" 2>&1
{ nproc; free -g; df -h /root /workspace; } > "$L/host.txt" 2>&1

mkdir -p $W $Q /root/hf/hub $W/out
cp -r $D/code/. $W/
cp -r $R/day1/frames $W/frames; cp $R/day1/frames_manifest.json $W/
[ "$ROLE" = pool ] && tar -xf $D/pool_frames.tar -C $W/
mark copy_frames_done

python -m pip install -q uv > /dev/null 2>&1
( timeout 1200 bash -c "uv venv -q /root/venv-vllm && VIRTUAL_ENV=/root/venv-vllm uv pip install -q vllm==0.33.0 nvidia-ml-py huggingface_hub ninja" > "$L/pip_vllm.log" 2>&1; mark pip_vllm_rc_$? ) &
P_VLLM=$!
( timeout 1200 bash -c "uv venv -q /root/venv-llmc && VIRTUAL_ENV=/root/venv-llmc uv pip install -q llmcompressor datasets pillow torchvision" > "$L/pip_llmc.log" 2>&1; mark pip_llmc_rc_$? ) &
P_LLMC=$!
MODELS="models--Qwen--Qwen3.5-2B"; [ "$ROLE" = pool ] && MODELS="$MODELS models--Qwen--Qwen3.5-27B"
for m in $MODELS; do cp -rL /workspace/hf-435/hub/$m /root/hf/hub/; done
du -sh /root/hf/hub/* > "$L/model_sizes.txt" 2>&1
mark copy_models_done
wait $P_VLLM; wait $P_LLMC
/root/venv-vllm/bin/python -c "import vllm,torch;print('vllm',vllm.__version__,'torch',torch.__version__)" > "$L/versions.txt" 2>&1

export PATH=/root/venv-vllm/bin:$PATH VLLM_USE_FLASHINFER_SAMPLER=0 HF_HOME=/root/hf HF_HUB_DISABLE_TELEMETRY=1
cd $W
export WS=$W HF_HUB_OFFLINE=1 FRAMES_DIR=$W/frames FRAMES_MANIFEST=$W/frames_manifest.json PYTHONUNBUFFERED=1
REV2=15852e8c16360a2fea060d615a32b45270f8a8fc; REV27=fc05daec18b0a78c049392ed2e771dde82bdf654
mark build_start_2b-fp8
FRAMES_DIR=$W/calib_frames timeout 900 /root/venv-llmc/bin/python day2_quant/quant_build.py --model 2B --scheme fp8 --out $Q/2b-fp8 > "$L/build_2b-fp8.log" 2>&1
mark build_end_2b-fp8_rc_$?

bench() {  # tag model gpu_util [추가 인자]
  local tag=$1 model=$2 u=$3; shift 3
  mark bench_start_$tag
  timeout 1200 /root/venv-vllm/bin/python day3_serving/serve_bench.py --model "$model" --tag $tag --gpu-util $u --out out/$tag "$@" > "$L/bench_$tag.log" 2>&1
  mark bench_end_${tag}_rc_$?; save
}
readp() {  # tag model [추가 인자]  검증 풀 판독
  local tag=$1 model=$2; shift 2
  mark read_start_$tag
  FRAMES_DIR=$W/pool_frames FRAMES_MANIFEST=$W/day3_pool/frames_manifest_pool.json timeout 2400 /root/venv-vllm/bin/python day2_quant/quant_read.py \
    --model "$model" --tag $tag --selection day3_pool/selection_pool.json --out out/$tag "$@" > "$L/read_$tag.log" 2>&1
  mark read_end_${tag}_rc_$?; save
}

if [ "$ROLE" = serve ]; then
  bench 2b_fp8_u85 $Q/2b-fp8 0.85                       # 첫 시작(컴파일 캐시 없음)
  bench 2b_fp8_u85_warm $Q/2b-fp8 0.85                  # 같은 컨테이너 두 번째 시작(캐시 있음)
  bench 2b_fp8_u40 $Q/2b-fp8 0.40 --levels 1,16,64      # VRAM을 적게 잡았을 때
  bench 2b_bf16_u85 Qwen/Qwen3.5-2B 0.85 --revision $REV2
else
  readp pool_2b_bf16 Qwen/Qwen3.5-2B --revision $REV2
  readp pool_2b_fp8 $Q/2b-fp8
  readp pool_27b_bf16 Qwen/Qwen3.5-27B --revision $REV27 --max-num-seqs 384 --logprobs 20   # 교사 후보, 증류용 상위 20개 확률 저장
  readp pool_27b_bf16_rep Qwen/Qwen3.5-27B --revision $REV27 --max-num-seqs 384 --order shuffle   # 27B 잡음 바닥
fi
mark DONE
touch $D/DONE_$CARD
selfstop done
sleep infinity
