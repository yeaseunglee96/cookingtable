#!/usr/bin/env bash
# S15P31E109-871: 운영 27B(793 LoRA)에서 구간 묶기 추가 학습 → 합치기 → FP8 변환(793과 같은 방식) → 평가 → 저장 → 스스로 삭제.
# 쓰기는 볼륨 s15p31e109-871-grouping-ft/ 아래에만 한다. 다른 폴더는 읽기만 한다.
# 읽기: 793 어댑터·학습 자료(s15p31e109-793-a100-lora/), 4-7 평가 사진·코드(s15p31e109-701-apifree/), 운영 FP8(s15p31e109-793-a100-lora/run2/model_fp8/).
set -u
R=/workspace/s15p31e109-871-grouping-ft
L=$R/logs; O=$R/out; mkdir -p "$L" "$O"; T=$L/timings.tsv
ID=$(tr "\0" "\n" < /proc/1/environ | sed -n "s/^RUNPOD_POD_ID=//p")
FP8REV=97f5941bf617e31c5e237364a8602ce3f03a551a
BFREV=fc05daec18b0a78c049392ed2e771dde82bdf654
P793=/workspace/s15p31e109-793-a100-lora
ADSHA=b351a2c9414f7409e56fd1713f25f25355fd4f7ca515a7d158884be8645a619e
mark() { echo -e "$(date -u +%s)\t$1" >> "$T"; echo "[$(date -u +%FT%TZ)] $1"; sync; }
save() { mkdir -p "$O"; for d in train new_fixed new_full prod_fixed; do [ -d /root/out/$d ] && (cd /root/out/$d && mkdir -p "$O/$d" && tar -cf - --exclude='*.safetensors' . | tar -xf - -C "$O/$d"); done
         [ -f /root/out/train/adapter/adapter_model.safetensors ] && mkdir -p "$O/train/adapter" && cp -u /root/out/train/adapter/adapter_model.safetensors "$O/train/adapter/"; sync; }
selfstop() { mark "self_stop_$1"; save; sleep 10; runpodctl remove pod "$ID" >> "$L/self_stop.log" 2>&1 || runpodctl stop pod "$ID" >> "$L/self_stop.log" 2>&1; }
( sleep $(( ${LIMIT_MIN:-200} * 60 )); selfstop watchdog ) &
( while sleep 120; do save; done ) &
( while sleep 10; do nvidia-smi --query-gpu=memory.used,utilization.gpu --format=csv,noheader >> "$L/gpu_mem.log" 2>/dev/null; done ) &
mark start
nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv > "$L/gpu.txt" 2>&1; nproc > "$L/nproc.txt"; free -g > "$L/mem.txt"; df -h /root /workspace > "$L/df0.txt"
W=/root/code; mkdir -p $W /root/ab123 /root/data /root/out /root/init_adapter
cp -r /workspace/s15p31e109-701-apifree/code/. $W/; cp -r $R/code/. $W/
sha256sum $W/*.py $W/app_prompts/* > "$L/code_sha256.txt"
cp $P793/out/train/adapter/adapter_model.safetensors /root/init_adapter/
echo "$ADSHA  /root/init_adapter/adapter_model.safetensors" | sha256sum -c > "$L/adapter_check.txt" 2>&1 || { selfstop adapter_sha_mismatch; sleep infinity; }
python -m pip install -q uv > "$L/pip_uv.log" 2>&1; mark pip_uv_rc_$?
( timeout 1800 bash -c "uv venv -q /root/venv && VIRTUAL_ENV=/root/venv uv pip install -q vllm==0.33.0 peft==0.21.3 accelerate==1.15.0 pillow flash-linear-attention==0.6.0"; echo "rc=$?";
  timeout 1800 /root/venv/bin/hf download Qwen/Qwen3.5-27B-FP8 --revision $FP8REV --local-dir /root/fp8base; echo "fp8_dl_rc=$?" ) > "$L/pip.log" 2>&1 &
PV=$!
SNAP=/workspace/hf-435/hub/models--Qwen--Qwen3.5-27B/snapshots/$BFREV
( mkdir -p /root/hf; if [ -f $SNAP/config.json ]; then cp -rL $SNAP /root/hf/q27; echo "copy rc=$?"; else echo "no snapshot on volume"; fi ) > "$L/copy27.log" 2>&1 &
PC=$!
tar --no-same-owner -xf /workspace/s15p31e109-701-apifree/data.tar -C /root/data; mark eval_data_rc_$?
tar --no-same-owner -xf $P793/train_data.tar -C /root/ab123; mark train_data_rc_$?
AB=/root/ab123; [ -f $AB/examples.json ] || AB=$(dirname "$(find /root/ab123 -name examples.json | head -1)")
wait $PC; mark copy27_done; wait $PV; mark pip_done; df -h /root /workspace > "$L/df1.txt"
if ! grep -q "copy rc=0" "$L/copy27.log"; then rm -rf /root/hf/q27; timeout 2400 /root/venv/bin/hf download Qwen/Qwen3.5-27B --revision $BFREV --local-dir /root/hf/q27 > "$L/hf_bf16.log" 2>&1; mark bf16_dl_rc_$?; fi
grep -q "fp8_dl_rc=0" "$L/pip.log" || { selfstop fp8_download_failed; sleep infinity; }
[ -f /root/hf/q27/config.json ] || { selfstop bf16_missing; sleep infinity; }
export PATH=/root/venv/bin:$PATH VLLM_USE_FLASHINFER_SAMPLER=0 HF_HUB_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1 PYTHONUNBUFFERED=1 HF_HOME=/root/hf
VIRTUAL_ENV=/root/venv uv pip freeze 2>/dev/null | grep -iE "^(torch|transformers|vllm|peft|accelerate|flash-linear-attention)==" > "$L/versions.txt"
python $W/build_mix.py $AB $R/text_examples.json /root/train ${READ_N:-130} > "$L/build_mix.log" 2>&1 || { selfstop build_mix_failed; sleep infinity; }
mark mix_done
PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True MAX_TRAIN_MIN=${TRAIN_MIN:-70} \
  python $W/train_cont.py --model /root/hf/q27 --data /root/train --out /root/out/train --merged /root/merged \
  --init-adapter /root/init_adapter --epochs ${EPOCHS:-2} --lr ${LR:-1e-4} > "$L/train.log" 2>&1
RC=$?; mark train_rc_$RC; save
[ -f /root/merged/config.json ] || { selfstop train_failed; sleep infinity; }
sha256sum /root/out/train/adapter/* > "$L/adapter_sha256.txt"; save
python $W/fp8_convert.py /root/merged /root/fp8base /root/fp8new > "$L/fp8_convert.log" 2>&1; RC=$?; mark fp8_convert_rc_$RC
[ -f /root/fp8new/config.json ] || { selfstop fp8_convert_failed; sleep infinity; }
rm -rf /root/merged; df -h /root /workspace > "$L/df2.txt"
serve() {  # 793·727과 같은 설정
  echo "vllm serve $1 --served-model-name q27 --port 8100 --max-model-len 65536 --limit-mm-per-prompt {\"image\":16} --gpu-memory-utilization 0.9 --seed 0 --max-num-seqs 32 --generation-config vllm" > "$L/cmd_$2.txt"
  vllm serve $1 --served-model-name q27 --port 8100 --max-model-len 65536 --limit-mm-per-prompt '{"image":16}' --gpu-memory-utilization 0.9 --seed 0 --max-num-seqs 32 --generation-config vllm > "$L/vllm_$2.log" 2>&1 &
  VP=$!
  for i in $(seq 1 600); do curl -sf localhost:8100/health >/dev/null && { mark ready_$2; return 0; }; kill -0 $VP 2>/dev/null || { mark vllm_died_$2; return 1; }; sleep 2; done
  mark vllm_timeout_$2; kill $VP; return 1
}
stopv() { kill $VP 2>/dev/null; for i in $(seq 1 60); do curl -sf localhost:8100/health >/dev/null || break; sleep 2; done; sleep 15; }
serve /root/fp8new new || { selfstop vllm_died_new; sleep infinity; }
cd $W
python $W/group_fixed.py $R/fixed_readings /root/out/new_fixed > "$L/new_fixed.log" 2>&1; mark new_fixed_rc_$?; save
python $W/run_pod.py --path b --data /root/data --out /root/out/new_full --phases seq > "$L/new_full.log" 2>&1; mark new_full_rc_$?; save
stopv
# 새 FP8을 볼륨에 올린다(교체 후보. 기준 미달이면 나중에 지운다). 운영 모델 재실행과 동시에 진행.
( FREE=$(df -BG --output=avail /workspace | tail -1 | tr -dc 0-9); echo "free_gb=$FREE";
  if [ "${FREE:-0}" -ge 34 ]; then mkdir -p $R/model_fp8 && cp -r /root/fp8new/. $R/model_fp8/ && (cd $R/model_fp8 && sha256sum *.safetensors > SHA256SUMS) && (cd /root/fp8new && sha256sum *.safetensors) > "$L/fp8new_sha256_local.txt"; echo "rc=$?"; else echo "rc=no_space"; fi ) > "$L/upload_fp8.log" 2>&1 &
PU=$!
serve $P793/run2/model_fp8 prod && { python $W/group_fixed.py $R/fixed_readings /root/out/prod_fixed > "$L/prod_fixed.log" 2>&1; mark prod_fixed_rc_$?; save; stopv; }
wait $PU; mark upload_fp8_done
save; touch $R/DONE; mark DONE
selfstop done
sleep infinity
