#!/usr/bin/env bash
# 마디 1-차 1단계 재현 준비. 모델 호출 없음, LFS 받지 않음.
# 쓰는 법(저장소 루트에서): bash experiments/boundary_detection/20261112_S15P31E109-564_human_anchor/setup.sh <빈 작업 폴더>
# 그다음: python <이 폴더>/sec8.py <작업 폴더>/ws/S15P31E109/docs/handoffs/S15P31E109-524/2b-vs-human <출력.json>
set -euo pipefail
OUT="$1"; mkdir -p "$OUT/ws/S15P31E109" "$OUT/ws/local-data/ek100_share_v1/data" "$OUT/ws/local-data/s524_2b/park"
B=origin/exp/S15P31E109-524-2b-self-judge          # 11/10 채점 코드와 장효준 단계 라벨이 있는 브랜치(07608bf727)
M=origin/master                                     # 2B 판독(20261107_ek100_2b_reading)과 Luna 1초 판독(371)
L=experiments/boundary_detection/20261101_S15P31E109-371_ek100_stable_view
git fetch -q origin exp/S15P31E109-524-2b-self-judge master
git archive "$B" docs/handoffs/S15P31E109-524 "$L/selection_stable_all.json" "$L/runs/tst_b120w448_v4f" \
  $(git ls-tree --name-only "$B" video/ek100_review/ | grep 'project.json$') | tar -x -C "$OUT/ws/S15P31E109"
# 8절은 공개 주석과 박재현 라벨을 쓰지 않는다. 불러오기만 통과하도록 빈 파일을 둔다.
echo "narration_id,participant_id,video_id,narration_timestamp,start_timestamp,stop_timestamp,start_frame,stop_frame,narration,verb,verb_class,noun,noun_class,all_nouns,all_noun_classes" \
  > "$OUT/ws/local-data/ek100_share_v1/data/EPIC_100_train.csv"
for c in P02_109_s120 P07_10_s1290 P15_02_s105 P22_05_s510 P27_103_s810 P28_04_s15 P30_05_s375 P37_101_s705; do
  printf 'start_s,end_s,label\n0,180,없음\n' > "$OUT/ws/local-data/s524_2b/park/$c.csv"
done
R=experiments/boundary_detection/20261107_ek100_2b_reading/runs
for r in base_e1 lora_e3 q_t4ep4_fp8_e3 t6ep1_e1; do
  mkdir -p "$OUT/ws/local-data/s524_2b/runs/$r"
  for c in $(git ls-tree --name-only "$M" "$R/$r/" | xargs -n1 basename); do
    git show "$M:$R/$r/$c/labels.json" > "$OUT/ws/local-data/s524_2b/runs/$r/$c.json" 2>/dev/null || true
  done
done
echo "준비 끝: $OUT/ws"
