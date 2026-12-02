#!/usr/bin/env bash
# 마디 4-7 (가) 2B 길 포드. master tools/runpod_serving(판 svc-20261112-a)을 고치지 않고 띄우되 로그·비밀 값은 이 마디 폴더에 둔다.
# 볼륨 s15p31e109-701-apifree/ 아래에만 쓴다. 모델·어댑터(s15p31e109-serving/models, hf-435, s15p31e109-ektrain3)는 읽기만.
# 하는 일: (1) vLLM 설치(serving start.sh와 같은 판) (2) launch.py로 재료·동작 서버와 처리기 (3) 입력 사진을 만들거나(먼저 뜬 포드) 볼륨에서 받음(설치와 나란히) (4) run_pod.py --path a
set -u
L=/workspace/s15p31e109-701-apifree/logs_a; OUTN=out_a
source /workspace/s15p31e109-701-apifree/code/common.sh
mark start
W=/root/code; S=/root/serving; mkdir -p $W $S /root/out_a /root/data; cp -r $R/code/. $W/; cp -r $R/code/serving/. $S/
sha256sum $S/* $S/prompts/* > "$L/serving_sha256.txt" 2>&1
mkdir -p $R/secret && chmod 700 $R/secret
[ -s $R/secret/api_key ] || python3 -c "import secrets; print(secrets.token_urlsafe(32))" > $R/secret/api_key
chmod 600 $R/secret/api_key
( timeout 900 bash -c "python -m pip install -q uv && uv venv -q /root/venv-prep && VIRTUAL_ENV=/root/venv-prep uv pip install -q imageio-ffmpeg==0.8.1 pillow" > "$L/pip_prep.log" 2>&1; frames /root/venv-prep/bin/python; echo $? > /root/frames_rc ) &
sleep 60
timeout 1500 bash -c "python -m pip install -q uv && uv venv -q /root/venv-vllm && VIRTUAL_ENV=/root/venv-vllm uv pip install -q vllm==0.33.0 transformers==5.20.2 peft==0.21.2 accelerate==1.15.0 pillow" > "$L/pip_vllm.log" 2>&1; mark pip_vllm_rc_$?
export PATH=/root/venv-vllm/bin:$PATH VLLM_USE_FLASHINFER_SAMPLER=0 HF_HUB_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1 PYTHONUNBUFFERED=1 HF_HOME=/root/hf
uv pip freeze 2>/dev/null | grep -iE "^(torch|transformers|peft|vllm|accelerate)==" > "$L/versions.txt"
SERVING_KEY_FILE=$R/secret/api_key python $S/launch.py --latest $S/latest.json --vol /workspace --logs "$L" > "$L/launch.log" 2>&1 &
for i in $(seq 1 900); do grep -q http_ready "$T" && break; grep -qE "_died_|_timeout" "$T" && { selfstop serving_failed; sleep infinity; }; sleep 2; done
mark serving_ready
for i in $(seq 1 1800); do [ -f /root/frames_rc ] && break; sleep 2; done
[ "$(cat /root/frames_rc 2>/dev/null)" = "0" ] || { mark frames_failed; selfstop frames_failed; sleep infinity; }
mark frames_ready
python $W/run_pod.py --path a --data /root/data --out /root/out_a --key $R/secret/api_key > "$L/run.log" 2>&1; mark run_rc_$?
save; touch $R/DONE_A; mark DONE
selfstop done
sleep infinity
