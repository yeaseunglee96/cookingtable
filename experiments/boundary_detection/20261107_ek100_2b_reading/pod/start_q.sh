#!/usr/bin/env bash
# 추가 등록 10(5사이클): 서빙 설정 FP8에서 학습 이득이 남는가. 시험 58편 3초. 볼륨 s15p31e109-ekq/ 아래에만 쓴다. 스스로 삭제.
set -u
R=${R_DIR:-/workspace/s15p31e109-ekq}
L=$R/logs; O=$R/out; mkdir -p "$L" "$O"; rm -f "$L/timings.tsv"
T=$L/timings.tsv
W=/root/run/ekq
mark() { echo -e "$(date -u +%s)\t$1" >> "$T"; echo "[$(date -u +%FT%TZ)] $1"; sync; }
ID=$(tr "\0" "\n" < /proc/1/environ | sed -n "s/^RUNPOD_POD_ID=//p")
save() { mkdir -p "$O"; (cd $W/out && tar --exclude='merged*' -cf - . | tar -xf - -C "$O"); sync; }
selfstop() { mark "self_stop_$1"; save; sleep 10; runpodctl remove pod "$ID" >> "$L/self_stop.log" 2>&1 || runpodctl stop pod "$ID" >> "$L/self_stop.log" 2>&1; }
( sleep $(( ${LIMIT_MIN:-75} * 60 )); selfstop watchdog ) &
mark start
mkdir -p $W/out $W/frames /root/hf/hub
cp -r /workspace/s15p31e109-ek2b/code/. $W/
cp -r /workspace/s15p31e109-ektrain/code/. $W/
cp -r $R/code/. $W/
tar -xf /workspace/s15p31e109-ek2b/ek_frames.tar -C $W/frames/
mark copy_frames_done
timeout 1200 bash -c "python -m pip install -q uv && uv venv -q /root/venv-vllm && VIRTUAL_ENV=/root/venv-vllm uv pip install -q vllm==0.33.0 huggingface_hub peft accelerate" > "$L/pip_vllm.log" 2>&1; mark pip_vllm_rc_$?
cp -rL /workspace/hf-435/hub/models--Qwen--Qwen3.5-2B /root/hf/hub/
cp -r /workspace/s15p31e109-435/day9/out/pod/train/ckpt_ep2 /root/ckpt_ep2
cp -r /workspace/s15p31e109-ektrain3/out/train_t4/ckpt_ep4 /root/t4ep4
cp -r /workspace/s15p31e109-ektrain3/out/train_t3/ckpt_ep2 /root/t3ep2
mark copy_models_done
export PATH=/root/venv-vllm/bin:$PATH VLLM_USE_FLASHINFER_SAMPLER=0 HF_HOME=/root/hf HF_HUB_DISABLE_TELEMETRY=1 PYTHONUNBUFFERED=1 HF_HUB_OFFLINE=1
cd $W
export FRAMES_DIR=$W/frames FRAMES_MANIFEST=$W/ek_manifest.json
python merge_t3.py --ep2 /root/ckpt_ep2 --t3 /root/t3ep2 --out out/merged_t3ep2 > "$L/merge.log" 2>&1; mark merge_rc_$?
echo '{"q_t3ep2_fp8_e3": {"model": "base", "every": 3}}' > arms_q1.json
timeout 900 python read_ek.py --model out/merged_t3ep2 --revision "" --quant fp8 --manifest ek_manifest.json --arms arms_q1.json --out out/read_q1 > "$L/read_q1.log" 2>&1; mark read_q1_rc_$?
echo '{"q_t3ep2_bf16_e3": {"model": "base", "every": 3}}' > arms_q2.json
timeout 900 python read_ek.py --model out/merged_t3ep2 --revision "" --manifest ek_manifest.json --arms arms_q2.json --out out/read_q2 > "$L/read_q2.log" 2>&1; mark read_q2_rc_$?
echo '{"q_t4ep4_fp8_e3": {"model": "lora", "every": 3}}' > arms_q3.json
timeout 900 python read_ek.py --quant fp8 --lora /root/t4ep4 --manifest ek_manifest.json --arms arms_q3.json --out out/read_q3 > "$L/read_q3.log" 2>&1; mark read_q3_rc_$?
echo '{"q_lora_fp8_e3": {"model": "lora", "every": 3}}' > arms_q4.json
timeout 900 python read_ek.py --quant fp8 --lora /root/ckpt_ep2 --manifest ek_manifest.json --arms arms_q4.json --out out/read_q4 > "$L/read_q4.log" 2>&1; mark read_q4_rc_$?
save
mark DONE
touch $R/DONE
selfstop done
sleep infinity
