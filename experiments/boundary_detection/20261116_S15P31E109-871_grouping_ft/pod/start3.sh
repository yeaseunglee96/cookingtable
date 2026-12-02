#!/usr/bin/env bash
# S15P31E109-871 run3: 운영 교체 후보 FP8 가중치를 볼륨에 온전히 저장한다(평가·학습 없음).
# 저장된 871 어댑터(sha256 7225083b…)를 원본 bf16에 합치고 793과 같은 FP8 변환을 한 뒤,
# 볼륨 s15p31e109-871-grouping-ft/model_fp8/에 복사하고 복사본을 다시 읽어 SHA-256을 Pod 디스크 원본과 대조한다.
set -u
R=/workspace/s15p31e109-871-grouping-ft
L=/root/logs; O=$R/run3; mkdir -p "$L" "$O"; T=$L/timings.tsv
ID=$(tr "\0" "\n" < /proc/1/environ | sed -n "s/^RUNPOD_POD_ID=//p")
FP8REV=97f5941bf617e31c5e237364a8602ce3f03a551a
BFREV=fc05daec18b0a78c049392ed2e771dde82bdf654
mark() { echo -e "$(date -u +%s)\t$1" >> "$T"; cp "$T" "$O/timings.tsv" 2>/dev/null; sync; }
save() { (cd /root && tar -cf - --exclude='vllm_*' logs) > /root/run3.tar && cp /root/run3.tar "$O/run3.tar.tmp" && mv "$O/run3.tar.tmp" "$O/run3.tar"; sync; }
selfstop() { mark "self_stop_$1"; save; sleep 10; runpodctl remove pod "$ID" >> "$L/self_stop.log" 2>&1 || runpodctl stop pod "$ID" >> "$L/self_stop.log" 2>&1; }
( sleep $(( ${LIMIT_MIN:-50} * 60 )); selfstop watchdog ) &
mark start
W=/root/code; mkdir -p $W /root/adapter; cp -r $R/code/. $W/
cp $R/out/train/adapter/adapter_model.safetensors /root/adapter/; sha256sum /root/adapter/adapter_model.safetensors > "$L/adapter_sha256.txt"
grep -q "^7225083be2bab6b26467a182dd8a332dcff18745b8c3d631711032850891215e " "$L/adapter_sha256.txt" || { selfstop adapter_sha_mismatch; sleep infinity; }
df -h /workspace > "$L/df_workspace_before.txt" 2>&1
python -m pip install -q uv > "$L/pip_uv.log" 2>&1
( timeout 1800 bash -c "uv venv -q /root/venv && VIRTUAL_ENV=/root/venv uv pip install -q vllm==0.33.0 peft==0.21.3 accelerate==1.15.0 pillow flash-linear-attention==0.6.0"; echo "rc=$?";
  timeout 1800 /root/venv/bin/hf download Qwen/Qwen3.5-27B-FP8 --revision $FP8REV --local-dir /root/fp8base; echo "fp8_dl_rc=$?" ) > "$L/pip.log" 2>&1 &
PV=$!
SNAP=/workspace/hf-435/hub/models--Qwen--Qwen3.5-27B/snapshots/$BFREV
( mkdir -p /root/hf; cp -rL $SNAP /root/hf/q27; echo "copy rc=$?" ) > "$L/copy27.log" 2>&1 &
PC=$!
wait $PC; wait $PV; mark ready_inputs
grep -q "copy rc=0" "$L/copy27.log" || { selfstop bf16_copy_failed; sleep infinity; }
grep -q "fp8_dl_rc=0" "$L/pip.log" || { selfstop fp8_download_failed; sleep infinity; }
export PATH=/root/venv/bin:$PATH HF_HUB_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1 PYTHONUNBUFFERED=1 HF_HOME=/root/hf
python $W/merge_adapter.py /root/adapter /root/hf/q27 /root/merged > "$L/merge.log" 2>&1; mark merge_rc_$?
python $W/fp8_convert.py /root/merged /root/fp8base /root/fp8new > "$L/fp8_convert.log" 2>&1; mark fp8_convert_rc_$?
[ -f /root/fp8new/config.json ] || { selfstop fp8_convert_failed; sleep infinity; }
(cd /root/fp8new && sha256sum $(ls | sort)) > "$L/fp8new_sha256_local.txt"
NEED=$(du -sBG /root/fp8new | tr -dc 0-9); echo "need_gb=$NEED" > "$L/space.txt"; df -h /workspace >> "$L/space.txt" 2>&1
mkdir -p $R/model_fp8 && cp -r /root/fp8new/. $R/model_fp8/; echo "cp_rc=$?" >> "$L/space.txt"; sync; mark copy_rc_done
(cd $R/model_fp8 && sha256sum $(ls | sort)) > "$L/fp8new_sha256_volume.txt"
if diff -q "$L/fp8new_sha256_local.txt" "$L/fp8new_sha256_volume.txt" >/dev/null; then mark volume_sha_match; cp "$L/fp8new_sha256_volume.txt" $R/model_fp8/SHA256SUMS.all; else mark volume_sha_MISMATCH; fi
df -h /workspace > "$L/df_workspace_after.txt" 2>&1
mark DONE; save
selfstop done
sleep infinity
