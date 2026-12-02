#!/usr/bin/env bash
# 처리기 포드의 시작 스크립트. 포드의 시작 명령: bash /workspace/s15p31e109-serving/code/start.sh
# 하는 일: (1) 볼륨 사용량 기록 (2) 비밀 값 파일이 없으면 만든다(값은 출력하지 않음) (3) vLLM 설치
#          (4) latest.json의 재료 모델이 볼륨에 없으면 합쳐 저장 (5) vLLM 서버 둘 + 처리기 HTTP(포트 8000)
# 환경 변수: LIMIT_MIN(선택, 분) 이 시간이 지나면 포드가 스스로 지워진다(시험용 안전장치. 비우면 계속 켜 둔다)
#            VOL(기본 /workspace)
# 볼륨에는 s15p31e109-serving/ 아래에만 쓴다. 다른 폴더(hf-435, s15p31e109-564-lora, s15p31e109-ektrain3)는 읽기만.
set -u
VOL=${VOL:-/workspace}
R=$VOL/s15p31e109-serving
C=$R/code
ID=$(tr "\0" "\n" < /proc/1/environ | sed -n "s/^RUNPOD_POD_ID=//p")
L=$R/logs/$(date -u +%Y%m%dT%H%M%SZ)_${ID:-local}
mkdir -p "$L"
ln -sfn "$L" $R/logs/latest_run
T=$L/timings.tsv
mark() { echo -e "$(date -u +%s)\t$1" >> "$T"; echo "[$(date -u +%FT%TZ)] $1"; sync; }
mark start
if [ -n "${LIMIT_MIN:-}" ]; then
  ( sleep $(( LIMIT_MIN * 60 )); mark self_remove_watchdog; runpodctl remove pod "$ID" >> "$L/self_stop.log" 2>&1 || runpodctl stop pod "$ID" >> "$L/self_stop.log" 2>&1 ) &
fi
df -h "$VOL" > "$L/df.txt" 2>&1
du -sh $R 2>/dev/null >> "$L/df.txt"
# 비밀 값: 처음 한 번 만든다. 값은 화면·로그에 쓰지 않는다
mkdir -p $R/secret && chmod 700 $R/secret
if [ ! -s $R/secret/api_key ]; then
  python3 -c "import secrets; print(secrets.token_urlsafe(32))" > $R/secret/api_key
  mark secret_created
fi
chmod 600 $R/secret/api_key
cp $C/latest.json $R/latest.json.from_code 2>/dev/null
[ -f $R/latest.json ] || cp $C/latest.json $R/latest.json
timeout 1500 bash -c "python -m pip install -q uv && uv venv -q /root/venv-vllm && VIRTUAL_ENV=/root/venv-vllm uv pip install -q vllm==0.33.0 transformers==5.20.2 peft==0.21.2 accelerate==1.15.0 pillow" > "$L/pip_vllm.log" 2>&1; mark pip_vllm_rc_$?
export PATH=/root/venv-vllm/bin:$PATH VLLM_USE_FLASHINFER_SAMPLER=0 HF_HUB_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1 PYTHONUNBUFFERED=1 HF_HOME=/root/hf
nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv > "$L/gpu.txt" 2>&1
uv pip freeze 2>/dev/null | grep -iE "^(torch|transformers|peft|vllm|accelerate)==" > "$L/versions.txt"
timeout 1200 python $C/merge_model.py --latest $R/latest.json --vol "$VOL" > "$L/merge.log" 2>&1; mark merge_rc_$?
python $C/launch.py --latest $R/latest.json --vol "$VOL" --logs "$L" > "$L/launch.log" 2>&1 &
sleep infinity
