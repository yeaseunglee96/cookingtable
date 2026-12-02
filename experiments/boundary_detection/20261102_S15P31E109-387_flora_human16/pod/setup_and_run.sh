#!/bin/bash
# S15P31E109-387: FLORA Human 원래 설정(4Hz·16초 창)으로 Dataset 16편 실행. 32GB 이상 GPU Pod에서 실행한다.
#
#   DATA=/workspace/flora387-input bash setup_and_run.sh
#
# DATA: prepare_input.py가 만든 폴더(source-manifest.json + videos/)를 올린 위치.
# 예산: 실행 단계는 BATCH_HOURS(기본 3.5시간) 뒤 자동 중단. 설치 시간을 합쳐 GPU 4시간 상한(사용자 승인).
# 끝나면 Pod는 직접 멈춰야 한다(자동 종료 없음). 결과: $TASK/flora387-results.tar.gz
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
DATA=${DATA:?DATA=<입력 폴더> 를 지정하세요}
TASK=${TASK:-/workspace/flora-results/S15P31E109-387}
BATCH_HOURS=${BATCH_HOURS:-3.5}
CODE_REVISION=b3f079b160a23f78026b72b80fb7a0e05c57eba8
export HF_HOME=/opt/hf-cache FLORA_MODEL_CACHE=/opt/flora-model-cache HF_HUB_DISABLE_TELEMETRY=1 TOKENIZERS_PARALLELISM=false
mkdir -p "$TASK" /opt/flora "$HF_HOME" "$FLORA_MODEL_CACHE"
exec > >(tee -a "$TASK/setup_and_run.log") 2>&1
date -u +"start %FT%TZ"
test -f "$DATA/source-manifest.json"
nvidia-smi --query-gpu=name,memory.total --format=csv,noheader | tee "$TASK/gpu-name.txt"

# 1) 패키지 (-182 setup.sh와 같은 버전)
python3 -m pip install --break-system-packages --no-cache-dir torch==2.11.0 torchvision==0.26.0 --index-url https://download.pytorch.org/whl/cu128
python3 -m pip install --break-system-packages --no-cache-dir "huggingface_hub>=0.30"

# 2) 공개 실행 코드를 고정 revision으로 받기 (가중치는 run.py가 models.json의 revision·sha256으로 받음)
python3 - <<PY
from huggingface_hub import snapshot_download
p = snapshot_download("nvidia/Flora-TempSeg", revision="$CODE_REVISION", allow_patterns=["batch_utils/**"],
                      local_dir="/opt/flora/source")
print("source", p)
PY
python3 -m pip install --break-system-packages --no-cache-dir -r /opt/flora/source/batch_utils/requirements.txt
python3 -m pip freeze > "$TASK/pip-freeze.txt"
cp "$HERE"/run.py "$HERE"/context_1fps.py "$HERE"/resume_support.py /opt/flora/
sha256sum /opt/flora/*.py | tee "$TASK/runner-sha256.txt"
( cd /opt/flora/source && find batch_utils -type f -print0 | sort -z | xargs -0 sha256sum ) > "$TASK/source-sha256.txt"

nvidia-smi --query-gpu=timestamp,name,memory.used,memory.total,utilization.gpu,power.draw --format=csv,noheader --loop=15 >> "$TASK/gpu.csv" &
MONITOR_PID=$!
trap 'kill "$MONITOR_PID" 2>/dev/null || true' EXIT

# 3) 가장 짧은 영상 1편으로 시험 -> 4) 같은 출력 폴더에서 나머지 이어서 (끝난 영상은 건너뜀)
RUN="$TASK/runs/human16_native"
python3 -u /opt/flora/run.py --source /opt/flora/source --data "$DATA" --output "$RUN" \
  --sampling-fps 4 --optimize-cpu --replay-windows --run-label native-4hz --limit 1
date -u +"smoke-done %FT%TZ"
set +e
timeout "${BATCH_HOURS}h" python3 -u /opt/flora/run.py --source /opt/flora/source --data "$DATA" --output "$RUN" \
  --sampling-fps 4 --optimize-cpu --replay-windows --run-label native-4hz
status=$?
set -e
date -u +"batch-exit $status %FT%TZ"   # 124 = 예산 시간 초과로 중단
echo "$status" > "$RUN/batch-exit-code.txt"
tar -czf "$TASK/flora387-results.tar.gz" -C "$TASK" runs setup_and_run.log gpu.csv gpu-name.txt pip-freeze.txt runner-sha256.txt source-sha256.txt
sha256sum "$TASK/flora387-results.tar.gz"
echo "Pod를 직접 멈춰 주세요."
