#!/bin/sh
# S15P31E109-428 추가 실험(사전 등록 13절) 실행 순서. 사용량 한도(STOP)면 멈추고, 같은 명령으로 다시 돌리면 실패한 호출만 다시 읽는다.
set -e
cd "$(dirname "$0")"
PY=../../../../ek100_share_v1/.venv/Scripts/python.exe
C=$(python -X utf8 -c "import json;print(' '.join(json.load(open('eval_clips.json',encoding='utf-8'))['clips']))")
python make_selections_ext.py 1
python run_read.py --split test --clips $C --conds U5 U6 U8 U10 --run test --workers 8
grep -q STOP ext_read.log 2>/dev/null && { echo "STOP 1단계"; exit 1; }
HF_HUB_OFFLINE=1 $PY -X utf8 score_lex.py runs/test > /dev/null
K=$(python -X utf8 -c "
import json
v=json.load(open('runs/test/lex/verdict.json',encoding='utf-8'))
k=4
for s in (5,6,8,10):
    if v[f'U{s} - U1']['stage']['diff'] < -0.03: break
    k=s
print(k)")
echo "k*=$K"
python make_selections_ext.py 2 $K
python run_read.py --split test --clips $C --conds S1_r4_m0_$K UC_r4_m0_$K S1_r8_m0_$K UC_r8_m0_$K S1_r4_m0_mid UC_r4_m0_mid S1_r8_m0_mid UC_r8_m0_mid --run test --workers 8
HF_HUB_OFFLINE=1 $PY -X utf8 score_lex.py runs/test > /dev/null
echo "done k*=$K"
