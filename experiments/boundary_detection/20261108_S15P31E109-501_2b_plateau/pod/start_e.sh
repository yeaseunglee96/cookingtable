#!/usr/bin/env bash
# 501 등록 E: 빠른 커널(fla-core, causal-conv1d) 설치 + 바뀜 표시 학습.
#  a0f: a0 처방 그대로(커널만 다름, 대조·속도 비교)   e1: 바뀜 표시(이웃 장면)   e2: 바뀜 표시(장면 사이 짧은 바뀜 포함)
# 모두 435 ep2에서 2바퀴, 448px, 3초 판독. 볼륨의 s15p31e109-501e/ 아래에만 쓴다. 자동 삭제. 키·토큰은 다루지 않는다.
set -u
R=${R_DIR:-/workspace/s15p31e109-501e}
L=$R/logs; O=$R/out; mkdir -p "$L" "$O"; rm -f "$L/timings.tsv"
T=$L/timings.tsv
W=/root/run/501e
mark() { echo -e "$(date -u +%s)\t$1" >> "$T"; echo "[$(date -u +%FT%TZ)] $1"; sync; }
ID=$(tr "\0" "\n" < /proc/1/environ | sed -n "s/^RUNPOD_POD_ID=//p")
save() { mkdir -p "$O"; (cd $W/out && tar --exclude='merged_ep*' --exclude='opt.pt' -cf - . | tar -xf - -C "$O"); sync; }
selfstop() { mark "self_stop_$1"; save; sleep 10; runpodctl remove pod "$ID" >> "$L/self_stop.log" 2>&1 || runpodctl stop pod "$ID" >> "$L/self_stop.log" 2>&1; }
( sleep $(( ${LIMIT_MIN:-120} * 60 )); selfstop watchdog ) &
mark start
mkdir -p $W/out $W/frames /root/hf/hub
cp -r /workspace/s15p31e109-ek2b/code/. $W/
cp -r $R/code/. $W/
tar -xf /workspace/s15p31e109-ek2b/ek_frames.tar -C $W/frames/
tar -xf /workspace/s15p31e109-ektrain/train_frames.tar -C $W/frames/
tar -xf /workspace/s15p31e109-ektrain6/train_more_frames.tar -C $W/frames/
mark copy_frames_done
timeout 1200 bash -c "python -m pip install -q uv && uv venv -q /root/venv-vllm && VIRTUAL_ENV=/root/venv-vllm uv pip install -q vllm==0.33.0 huggingface_hub peft accelerate" > "$L/pip_vllm.log" 2>&1; mark pip_vllm_rc_$?
# 빠른 커널: fla-core(순수 Triton, transformers 버전 유지), causal-conv1d(맞는 휠이 있으면). 실패해도 계속(대체 경로로 학습).
timeout 900 bash -c "VIRTUAL_ENV=/root/venv-vllm uv pip install fla-core==0.6.0 && VIRTUAL_ENV=/root/venv-vllm uv pip install --no-build-isolation causal-conv1d==1.7.0" > "$L/pip_kernels.log" 2>&1; mark pip_kernels_rc_$?
/root/venv-vllm/bin/python -c "import sys,torch,transformers;from transformers.utils.import_utils import is_flash_linear_attention_available as F,is_causal_conv1d_available as C;print(sys.version.split()[0],torch.__version__,torch.version.cuda,transformers.__version__,'fla',F(),'cconv',C(),torch.cuda.get_device_name(0),torch.cuda.get_device_capability())" > "$L/kernels_check.txt" 2>&1
cp -rL /workspace/hf-435/hub/models--Qwen--Qwen3.5-2B /root/hf/hub/
cp -r /workspace/s15p31e109-435/day9/out/pod/train/ckpt_ep2 /root/ckpt_ep2
mark copy_models_done
export PATH=/root/venv-vllm/bin:$PATH VLLM_USE_FLASHINFER_SAMPLER=0 HF_HOME=/root/hf HF_HUB_DISABLE_TELEMETRY=1 PYTHONUNBUFFERED=1 HF_HUB_OFFLINE=1
cd $W
export FRAMES_DIR=$W/frames
for a in ${ARMS:-a0f e1 e2}; do
  case $a in
    a0f) WIN=train_std.json; P="" ;;
    e1) WIN=train_chg.json; P=prompt_read_chg.txt ;;
    e2) WIN=train_chgmid.json; P=prompt_read_chg.txt ;;
  esac
  mark train_${a}_start
  PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True MAX_TRAIN_MIN=${TRAIN_MIN:-50} timeout 4200 python train_obj.py --windows $WIN --init /root/ckpt_ep2 --out out/$a --epochs 2 > "$L/train_$a.log" 2>&1
  mark train_${a}_rc_$?
  save
  echo "{\"${a}_e3\": {\"model\": \"lora\", \"every\": 3}}" > arms_$a.json
  READ_PROMPT=$P FRAMES_MANIFEST=$W/ek_manifest.json timeout 900 python read_w.py --manifest ek_manifest.json --arms arms_$a.json --lora out/$a/ckpt_ep2 --out out/read_$a > "$L/read_$a.log" 2>&1
  mark read_${a}_rc_$?
  save
done
mark DONE
touch $R/DONE
selfstop done
sleep infinity
