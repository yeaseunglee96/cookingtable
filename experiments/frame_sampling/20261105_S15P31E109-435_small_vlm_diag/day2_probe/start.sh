#!/usr/bin/env bash
# S15P31E109-435 2일차 원인 확인 Pod 시작 스크립트. 볼륨의 s15p31e109-435/day2_probe/ 아래에만 쓴다.
# 끝나거나 80분이 지나면 Pod가 스스로 삭제된다(실패 시 정지). 키·토큰은 다루지 않는다.
set -u
R=/workspace/s15p31e109-435
D=$R/day2_probe
L=$D/logs; O=$D/out; mkdir -p "$L" "$O"
T=$L/timings.tsv
mark() { echo -e "$(date -u +%s)\t$1" >> "$T"; echo "[$(date -u +%FT%TZ)] $1"; sync; }
ID=$(tr "\0" "\n" < /proc/1/environ | sed -n "s/^RUNPOD_POD_ID=//p")
selfstop() {
  mark "self_stop_$1"
  cp -r /root/run/s15/day2/w/day2_probe/runs/. "$O/" 2>/dev/null; sync; sleep 10
  runpodctl remove pod "$ID" >> "$L/self_stop.log" 2>&1 || runpodctl stop pod "$ID" >> "$L/self_stop.log" 2>&1
}
( sleep 4800; selfstop watchdog_80min ) &
mark start_$(date -u +%H%M)
nvidia-smi --query-gpu=name,memory.total,driver_version,pcie.link.gen.max,pcie.link.width.max --format=csv > "$L/gpu.txt" 2>&1
nproc > "$L/cpu.txt"; free -g >> "$L/cpu.txt"; df -h /root /workspace >> "$L/cpu.txt"

# 1) 코드·프레임·모델을 컨테이너 로컬 디스크로 복사 (볼륨에서 직접 읽지 않는다)
mkdir -p /root/run/s15/day2/w /root/hf/hub  # vlm_read.py가 parents[3]를 바로 계산하므로 깊이 3 이상 필요
cp -r $D/code/. /root/run/s15/day2/w/
cp -r $R/day1/frames /root/run/s15/day2/w/frames; cp $R/day1/frames_manifest.json /root/run/s15/day2/w/
mark copy_frames_done
for m in models--Qwen--Qwen3.5-2B models--Qwen--Qwen3.5-0.8B; do cp -rL /workspace/hf-435/hub/$m /root/hf/hub/; done  # 스냅샷은 blobs 링크라 따라가 복사한다
mark copy_models_done
du -sh /root/hf/hub/* > "$L/model_sizes.txt" 2>&1

# 2) 설치 (1일차 판독 때와 같은 버전, pip 캐시는 볼륨)
export PIP_CACHE_DIR=/workspace/.pip-cache-435
python -m pip install -q "transformers==5.22.1" accelerate pillow nvidia-ml-py "flash-linear-attention==0.5.2" > "$L/pip_base.log" 2>&1; mark pip_base_rc_$?
timeout 900 python -m pip install -q "causal-conv1d==1.7.0" --no-build-isolation > "$L/pip_cc1d.log" 2>&1; mark pip_cc1d_rc_$?
python -c "import fla,causal_conv1d,transformers,torch,triton;print('fla',fla.__version__,'cc1d',causal_conv1d.__version__,'tf',transformers.__version__,'torch',torch.__version__,'triton',triton.__version__)" > "$L/versions.txt" 2>&1
mark versions

# 3) HF generate 측정: 2B → 0.8B
cd /root/run/s15/day2/w
export WS=/root/run/s15/day2/w HF_HOME=/root/hf HF_HUB_OFFLINE=1 FRAMES_DIR=/root/run/s15/day2/w/frames FRAMES_MANIFEST=/root/run/s15/day2/w/frames_manifest.json PYTHONUNBUFFERED=1
for spec in "2B hf_2b" "0.8B hf_08b"; do
  set -- $spec
  mark probe_start_$2
  timeout 1500 python day2_probe/probe.py --model "$1" --clip ai100-886cc7d97a57 --windows 8 --batches 2,4,8 --static --out day2_probe/runs/$2 > "$L/$2.log" 2>&1
  mark probe_end_$2_rc_$?
  cp -r day2_probe/runs/$2 "$O/" 2>/dev/null
done

# 4) vLLM 비교 (별도 가상환경, 설치 15분 제한)
python -m pip install -q uv > /dev/null 2>&1
timeout 900 bash -c "uv venv -q /root/venv-vllm && VIRTUAL_ENV=/root/venv-vllm uv pip install -q vllm nvidia-ml-py" > "$L/pip_vllm.log" 2>&1; mark pip_vllm_rc_$?
/root/venv-vllm/bin/python -c "import vllm,torch,transformers;print('vllm',vllm.__version__,'torch',torch.__version__,'tf',transformers.__version__)" > "$L/versions_vllm.txt" 2>&1
for spec in "2B vllm_2b" "0.8B vllm_08b"; do
  set -- $spec
  mark vllm_start_$2
  timeout 900 /root/venv-vllm/bin/python day2_probe/vllm_probe.py --model "$1" --clip ai100-886cc7d97a57 --windows 32 --out day2_probe/runs/$2 > "$L/$2.log" 2>&1
  mark vllm_end_$2_rc_$?
  cp -r day2_probe/runs/$2 "$O/" 2>/dev/null
done

mark DONE
touch $D/DONE
selfstop done
sleep infinity
