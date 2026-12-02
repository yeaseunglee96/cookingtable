#!/usr/bin/env bash
# 마디 4-16 채점 포드(4-13 9B와 같은 RTX PRO 4500 32GB가 첫 순위). 볼륨 s15p31e109-723-9b-distill/ 아래에만 쓴다.
# 읽기만: 채점 입력 사진 s15p31e109-701-apifree/data.tar.
# 하는 일: 설치·9B 받기를 미리 해 두고 → 학습 포드의 ADAPTER_READY를 기다림 → merge9.py로 어댑터를 9B에 합침(포드 디스크)
#          → 4-13과 같은 vLLM 인자로 띄움 → run_small.py(4-13 파일 그대로, seq → conc) → 스스로 삭제.
set -u
TAG=e; source /workspace/s15p31e109-723-9b-distill/code/common.sh
mkdir -p /root/data; tar --no-same-owner -xf /workspace/s15p31e109-701-apifree/data.tar -C /root/data; mark data_rc_$?
for i in $(seq 1 1260); do [ -f $R/ADAPTER_READY ] && break; [ -f $R/STOP ] && break; sleep 10; done
[ -f $R/ADAPTER_READY ] || { selfstop no_adapter; sleep infinity; }
mark adapter_seen
python $W/merge9.py --model $M --adapter $R/out/train/adapter --merged /root/merged > "$L/merge.log" 2>&1; mark merge_rc_$?
[ -f /root/merged/config.json ] || { selfstop merge_failed; sleep infinity; }
mark d9_serve_start
echo "vllm serve /root/merged --served-model-name d9 --port 8100 --max-model-len 65536 --limit-mm-per-prompt {\"image\":16} --gpu-memory-utilization 0.9 --seed 0 --max-num-seqs 32 --generation-config vllm" > "$L/cmd_d9.txt"
vllm serve /root/merged --served-model-name d9 --port 8100 --max-model-len 65536 --limit-mm-per-prompt '{"image":16}' --gpu-memory-utilization 0.9 --seed 0 --max-num-seqs 32 --generation-config vllm > "$L/vllm_d9.log" 2>&1 &
VP=$!
for i in $(seq 1 600); do curl -sf localhost:8100/health >/dev/null && break; kill -0 $VP 2>/dev/null || { mark vllm_died; selfstop vllm_died; sleep infinity; }; sleep 2; done
mark d9_ready
mkdir -p /root/out/d9
timeout 5400 python $W/run_small.py --model d9 --data /root/data --out /root/out/d9 > "$L/run_d9.log" 2>&1; mark d9_run_rc_$?
save; touch $R/DONE_E; mark DONE
selfstop done
sleep infinity
