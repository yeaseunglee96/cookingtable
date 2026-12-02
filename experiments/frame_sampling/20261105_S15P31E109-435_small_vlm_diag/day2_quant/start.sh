#!/usr/bin/env bash
# S15P31E109-435 2일차 양자화 비교 Pod 시작 스크립트 (preregistration.md). 2차 실행: 1차에서 실패한 조건만 다시 한다. 볼륨의 s15p31e109-435/day2_quant/ 아래에만 쓴다.
# 끝나거나 80분이 지나면 Pod가 스스로 삭제된다(실패 시 정지). 키·토큰은 다루지 않는다(공개 모델·공개 PyPI).
set -u
R=/workspace/s15p31e109-435
D=$R/day2_quant
L=$D/logs2; O=$D/out2; mkdir -p "$L" "$O"   # 1차 결과(logs/, out/)는 그대로 둔다
T=$L/timings.tsv
W=/root/run/s15/day2/w          # vlm_read.py가 parents[3]을 바로 계산하므로 깊이 3 이상
Q=/root/q                        # 직접 만든 양자화본
mark() { echo -e "$(date -u +%s)\t$1" >> "$T"; echo "[$(date -u +%FT%TZ)] $1"; sync; }
ID=$(tr "\0" "\n" < /proc/1/environ | sed -n "s/^RUNPOD_POD_ID=//p")
save() { cp -r $W/day2_quant/runs/. "$O/" 2>/dev/null; for b in $Q/*/build_record.json; do [ -f "$b" ] && cp "$b" "$O/build_$(basename $(dirname $b)).json"; done; sync; }
selfstop() { mark "self_stop_$1"; save; sleep 10; runpodctl remove pod "$ID" >> "$L/self_stop.log" 2>&1 || runpodctl stop pod "$ID" >> "$L/self_stop.log" 2>&1; }
( sleep 4800; selfstop watchdog_80min ) &   # 1차 약 1.05달러 + 2차 상한 3.3달러 < 승인 상한 5달러
mark start_$(date -u +%H%M)
nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv > "$L/gpu.txt" 2>&1
{ nproc; free -g; df -h /root /workspace; } > "$L/host.txt" 2>&1

# 1) 코드·프레임 (로컬 디스크)
mkdir -p $W $Q /root/hf/hub
cp -r $D/code/. $W/
cp -r $R/day1/frames $W/frames; cp $R/day1/frames_manifest.json $W/
tar -xf $D/calib_frames.tar -C $W/
mark copy_frames_done

# 2) 설치는 뒤에서 (vLLM 가상환경, llm-compressor 가상환경)
python -m pip install -q uv > /dev/null 2>&1
( timeout 1200 bash -c "uv venv -q /root/venv-vllm && VIRTUAL_ENV=/root/venv-vllm uv pip install -q vllm==0.33.0 nvidia-ml-py huggingface_hub ninja" > "$L/pip_vllm.log" 2>&1; mark pip_vllm_rc_$? ) &
P_VLLM=$!
( timeout 1200 bash -c "uv venv -q /root/venv-llmc && VIRTUAL_ENV=/root/venv-llmc uv pip install -q llmcompressor datasets pillow torchvision" > "$L/pip_llmc.log" 2>&1; mark pip_llmc_rc_$?   # torchvision: 1차에서 없어서 프로세서 로딩 실패
  /root/venv-llmc/bin/python -c "from transformers import Qwen3_5ForConditionalGeneration" > /dev/null 2>&1 || {
    VIRTUAL_ENV=/root/venv-llmc uv pip install -q "transformers==5.22.1" >> "$L/pip_llmc.log" 2>&1; mark pip_llmc_tf_pin_rc_$?; }
  /root/venv-llmc/bin/python -c "import llmcompressor,transformers,torch;print('llmc',llmcompressor.__version__,'tf',transformers.__version__,'torch',torch.__version__)" > "$L/versions_llmc.txt" 2>&1 ) &
P_LLMC=$!

# 3) BF16 모델 복사 (볼륨 캐시 → 로컬, 링크를 따라가 복사)
for m in models--Qwen--Qwen3.5-2B models--Qwen--Qwen3.5-0.8B models--Qwen--Qwen3.5-27B; do cp -rL /workspace/hf-435/hub/$m /root/hf/hub/; done
du -sh /root/hf/hub/* > "$L/model_sizes.txt" 2>&1
mark copy_models_done

wait $P_VLLM
/root/venv-vllm/bin/python -c "import vllm,torch,transformers;print('vllm',vllm.__version__,'torch',torch.__version__,'tf',transformers.__version__)" > "$L/versions_vllm.txt" 2>&1
# 4) 27B 공식 양자화본은 판독과 함께 뒤에서 받는다 (리비전 고정)
export HF_HOME=/root/hf HF_HUB_DISABLE_TELEMETRY=1
( HF_HUB_OFFLINE=0 /root/venv-vllm/bin/python - > "$L/hf_27b_quant.log" 2>&1 <<'EOF'
import time
from huggingface_hub import snapshot_download
for m, r in (("Qwen/Qwen3.5-27B-FP8", "97f5941bf617e31c5e237364a8602ce3f03a551a"), ("Qwen/Qwen3.5-27B-GPTQ-Int4", "8f0c09f227ae570e79617c6d9172b59df9c16081")):
    t = time.time(); snapshot_download(m, revision=r); print(m, round(time.time() - t, 1), "s", flush=True)
EOF
  mark hf_27b_quant_rc_$? ) &
P_DL=$!

cd $W
export PATH=/root/venv-vllm/bin:$PATH VLLM_USE_FLASHINFER_SAMPLER=0  # FlashInfer 샘플러는 nvcc·ninja로 즉석 빌드가 필요해 끈다(탐욕 생성이라 결과와 무관)
export WS=$W HF_HUB_OFFLINE=1 FRAMES_DIR=$W/frames FRAMES_MANIFEST=$W/frames_manifest.json PYTHONUNBUFFERED=1 VLLM_LOGGING_LEVEL=INFO
REV2=15852e8c16360a2fea060d615a32b45270f8a8fc; REV08=2fc06364715b967f1860aea9cf38778875588b17; REV27=fc05daec18b0a78c049392ed2e771dde82bdf654
read_run() {  # tag, model, [추가 인자...]
  local tag=$1 model=$2; shift 2
  mark read_start_$tag
  timeout 1800 /root/venv-vllm/bin/python day2_quant/quant_read.py --model "$model" --tag $tag --out day2_quant/runs/$tag "$@" > "$L/read_$tag.log" 2>&1
  mark read_end_${tag}_rc_$?
  save
}
build() {  # model, scheme, dir
  mark build_start_$3
  FRAMES_DIR=$W/calib_frames timeout 1800 /root/venv-llmc/bin/python day2_quant/quant_build.py --model $1 --scheme $2 --out $Q/$3 > "$L/build_$3.log" 2>&1
  mark build_end_${3}_rc_$?
}

# 5) 2차 실행 순서 (1차 실패: 양자화본 만들기 ImportError, 27B max_num_seqs 초과)
read_run 2b_bf16 Qwen/Qwen3.5-2B --revision $REV2          # 같은 기계의 시간 기준선
wait $P_LLMC
build 2B fp8 2b-fp8
[ -f $Q/2b-fp8/config.json ] && read_run 2b_fp8 $Q/2b-fp8
build 2B w4a16 2b-w4a16
[ -f $Q/2b-w4a16/config.json ] && read_run 2b_w4a16 $Q/2b-w4a16
wait $P_DL
read_run 27b_bf16 Qwen/Qwen3.5-27B --revision $REV27 --max-num-seqs 384
read_run 27b_fp8 Qwen/Qwen3.5-27B-FP8 --revision 97f5941bf617e31c5e237364a8602ce3f03a551a --max-num-seqs 384
read_run 27b_int4 Qwen/Qwen3.5-27B-GPTQ-Int4 --revision 8f0c09f227ae570e79617c6d9172b59df9c16081 --max-num-seqs 384
read_run 08b_bf16 Qwen/Qwen3.5-0.8B --revision $REV08
build 0.8B fp8 08b-fp8
[ -f $Q/08b-fp8/config.json ] && read_run 08b_fp8 $Q/08b-fp8

mark DONE
touch $D/DONE
selfstop done
sleep infinity
