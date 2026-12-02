#!/usr/bin/env bash
# 마디 4-16 학습 포드(48GB 이상, 시간당 2달러 이하). 볼륨 s15p31e109-723-9b-distill/ 아래에만 쓴다.
# 읽기만: 선생 답·학습 사진 s15p31e109-716-27b-sonnet-distill/train_data.tar(마디 4-15가 만든 것, 고치지 않음).
# 하는 일: 설치 → 9B 받기 → train27.py(4-15 파일 그대로)로 LoRA 학습 → 어댑터·학습 보고를 볼륨 out/train/에 → ADAPTER_READY → 스스로 삭제.
set -u
TAG=t; source /workspace/s15p31e109-723-9b-distill/code/common.sh
mkdir -p /root/train; tar --no-same-owner -xf /workspace/s15p31e109-716-27b-sonnet-distill/train_data.tar -C /root/train; mark train_data_rc_$?
sha256sum /workspace/s15p31e109-716-27b-sonnet-distill/train_data.tar /root/train/examples.json > "$L/train_data_sha256.txt"
PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True MAX_TRAIN_MIN=${TRAIN_MIN:-120} \
  python $W/train27.py --model $M --data /root/train --out /root/out/train --merged /root/merged > "$L/train.log" 2>&1
mark train_rc_$?
[ -f /root/out/train/adapter/adapter_model.safetensors ] || { selfstop train_failed; sleep infinity; }
sha256sum /root/out/train/adapter/* > /root/out/train/adapter_sha256.txt; save
touch $R/ADAPTER_READY; mark DONE
selfstop done
sleep infinity
