#!/usr/bin/env bash
# S15P31E109-871 run2: run1의 평가 결과가 볼륨 용량 초과로 깨져 다시 평가한다. 재학습하지 않는다.
# run1이 저장한 어댑터를 합치기 → 같은 FP8 변환 → (가) 새 모델 고정 판독 묶기(run1과 같은지 확인) (나) 새 모델 23편 전체 흐름 (다) 운영 FP8 고정 판독 묶기 → 저장 → 스스로 삭제.
# 결과는 Pod 디스크에서 다 만든 뒤 마지막에 한 번 볼륨으로 옮긴다(크기 0 파일 검사). FP8 가중치는 볼륨에 올리지 않는다(여유 부족).
set -u
R=/workspace/s15p31e109-871-grouping-ft
L=/root/logs; O=$R/run2; mkdir -p "$L" "$O"; T=$L/timings.tsv
ID=$(tr "\0" "\n" < /proc/1/environ | sed -n "s/^RUNPOD_POD_ID=//p")
FP8REV=97f5941bf617e31c5e237364a8602ce3f03a551a
BFREV=fc05daec18b0a78c049392ed2e771dde82bdf654
P793=/workspace/s15p31e109-793-a100-lora
mark() { echo -e "$(date -u +%s)\t$1" >> "$T"; cp "$T" "$O/timings.tsv" 2>/dev/null; sync; }
save() { mkdir -p "$O"; (cd /root && tar -cf - logs out) > /root/run2.tar && cp /root/run2.tar "$O/run2.tar.tmp" && mv "$O/run2.tar.tmp" "$O/run2.tar"; sync; ls -l "$O/run2.tar" >> "$L/save.log"; }
selfstop() { mark "self_stop_$1"; save; sleep 10; runpodctl remove pod "$ID" >> "$L/self_stop.log" 2>&1 || runpodctl stop pod "$ID" >> "$L/self_stop.log" 2>&1; }
( sleep $(( ${LIMIT_MIN:-90} * 60 )); selfstop watchdog ) &
( while sleep 10; do nvidia-smi --query-gpu=memory.used,utilization.gpu --format=csv,noheader >> "$L/gpu_mem.log" 2>/dev/null; done ) &
mark start
nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv > "$L/gpu.txt" 2>&1
W=/root/code; mkdir -p $W /root/data /root/out /root/adapter
cp -r /workspace/s15p31e109-701-apifree/code/. $W/; cp -r $R/code/. $W/
sha256sum $W/*.py $W/app_prompts/* > "$L/code_sha256.txt"
cp $R/out/train/adapter/adapter_model.safetensors /root/adapter/ ; sha256sum /root/adapter/adapter_model.safetensors > "$L/adapter_sha256.txt"
grep -q "^7225083be2bab6b26467a182dd8a332dcff18745b8c3d631711032850891215e " "$L/adapter_sha256.txt" || { selfstop adapter_sha_mismatch; sleep infinity; }
python -m pip install -q uv > "$L/pip_uv.log" 2>&1
( timeout 1800 bash -c "uv venv -q /root/venv && VIRTUAL_ENV=/root/venv uv pip install -q vllm==0.33.0 peft==0.21.3 accelerate==1.15.0 pillow flash-linear-attention==0.6.0"; echo "rc=$?";
  timeout 1800 /root/venv/bin/hf download Qwen/Qwen3.5-27B-FP8 --revision $FP8REV --local-dir /root/fp8base; echo "fp8_dl_rc=$?" ) > "$L/pip.log" 2>&1 &
PV=$!
SNAP=/workspace/hf-435/hub/models--Qwen--Qwen3.5-27B/snapshots/$BFREV
( mkdir -p /root/hf; cp -rL $SNAP /root/hf/q27; echo "copy rc=$?" ) > "$L/copy27.log" 2>&1 &
PC=$!
tar --no-same-owner -xf /workspace/s15p31e109-701-apifree/data.tar -C /root/data; mark eval_data_rc_$?
wait $PC; wait $PV; mark ready_inputs
grep -q "copy rc=0" "$L/copy27.log" || { selfstop bf16_copy_failed; sleep infinity; }
grep -q "fp8_dl_rc=0" "$L/pip.log" || { selfstop fp8_download_failed; sleep infinity; }
export PATH=/root/venv/bin:$PATH VLLM_USE_FLASHINFER_SAMPLER=0 HF_HUB_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1 PYTHONUNBUFFERED=1 HF_HOME=/root/hf
VIRTUAL_ENV=/root/venv uv pip freeze 2>/dev/null | grep -iE "^(torch|transformers|vllm|peft|accelerate|flash-linear-attention)==" > "$L/versions.txt"
python $W/merge_adapter.py /root/adapter /root/hf/q27 /root/merged > "$L/merge.log" 2>&1; mark merge_rc_$?
[ -f /root/merged/config.json ] || { selfstop merge_failed; sleep infinity; }
python $W/fp8_convert.py /root/merged /root/fp8base /root/fp8new > "$L/fp8_convert.log" 2>&1; mark fp8_convert_rc_$?
[ -f /root/fp8new/config.json ] || { selfstop fp8_convert_failed; sleep infinity; }
(cd /root/fp8new && sha256sum *.safetensors) > "$L/fp8new_sha256.txt"; rm -rf /root/merged
serve() {
  echo "vllm serve $1 --served-model-name q27 --port 8100 --max-model-len 65536 --limit-mm-per-prompt {\"image\":16} --gpu-memory-utilization 0.9 --seed 0 --max-num-seqs 32 --generation-config vllm" > "$L/cmd_$2.txt"
  vllm serve $1 --served-model-name q27 --port 8100 --max-model-len 65536 --limit-mm-per-prompt '{"image":16}' --gpu-memory-utilization 0.9 --seed 0 --max-num-seqs 32 --generation-config vllm > "$L/vllm_$2.log" 2>&1 &
  VP=$!
  for i in $(seq 1 600); do curl -sf localhost:8100/health >/dev/null && { mark ready_$2; return 0; }; kill -0 $VP 2>/dev/null || { mark vllm_died_$2; return 1; }; sleep 2; done
  mark vllm_timeout_$2; kill $VP; return 1
}
stopv() { kill $VP 2>/dev/null; for i in $(seq 1 60); do curl -sf localhost:8100/health >/dev/null || break; sleep 2; done; sleep 15; }
cd $W
serve /root/fp8new new || { selfstop vllm_died_new; sleep infinity; }
python $W/group_fixed.py $R/fixed_readings /root/out/new_fixed > "$L/new_fixed.log" 2>&1; mark new_fixed_rc_$?; save
python $W/run_pod.py --path b --data /root/data --out /root/out/new_full --phases seq > "$L/new_full.log" 2>&1; mark new_full_rc_$?; save
stopv
serve $P793/run2/model_fp8 prod && { python $W/group_fixed.py $R/fixed_readings /root/out/prod_fixed > "$L/prod_fixed.log" 2>&1; mark prod_fixed_rc_$?; stopv; }
mark DONE; save; touch $R/run2/DONE
selfstop done
sleep infinity
