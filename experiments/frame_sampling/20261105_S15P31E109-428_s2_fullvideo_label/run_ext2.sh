#!/bin/sh
# S15P31E109-428 사전 등록 14절 실행 순서(10클립). 사용량 한도(STOP)면 멈추고, 같은 명령으로 다시 돌리면 실패한 호출만 다시 읽는다.
set -e
cd "$(dirname "$0")"
PY=../../../../ek100_share_v1/.venv/Scripts/python.exe
C=$(python -X utf8 -c "import json;print(' '.join(json.load(open('eval_clips10.json',encoding='utf-8'))['clips']))")
B=$(python -X utf8 -c "import json;print(' '.join(json.load(open('selections/test/U1rB.json',encoding='utf-8'))))")
# 1단계: 이음새 지시문 3변형(4초마다) + 재판독 6클립
python run_read_ctx.py --clips $C --conds U4 --variants ctx prev both --run test --workers 8
grep -q STOP ext2_read.log && { echo "STOP 1단계"; exit 1; }
python run_read.py --split test --clips $B --conds U1rB --run test --workers 6
grep -q STOP ext2_read.log && { echo "STOP 재판독"; exit 1; }
HF_HUB_OFFLINE=1 $PY -X utf8 score14.py --conds U1 U1r10 U4 U4_ctx U4_prev U4_both --pairs U4_ctx:U4 U4_prev:U4 U4_both:U4 U1r10:U1 > /dev/null
V=$(python -X utf8 -c "
import json
d=json.load(open('runs/test/lex/s14.json',encoding='utf-8'));c=d['conds'];p=d['pairs']
ok=[v for v in ('ctx','prev','both') if c[f'U4_{v}']['seam_chg']<c['U4']['seam_chg'] and p[f'U4_{v} - U4']['stage']['diff']>=-0.03]
print(max(ok,key=lambda v:c[f'U4_{v}']['time']) if ok else 'none')")
echo "chosen=$V"
# 2단계: 고른 지시문으로 8초마다와 S1 지점(7.5초당 1개) 조건
if [ "$V" = "none" ]; then S=""; else
  python run_read_ctx.py --clips $C --conds U8 S1_r8_m0_8 UC_r8_m0_8 S1_r8_m0_mid UC_r8_m0_mid --variants $V --run test --workers 8
  grep -q STOP ext2_read.log && { echo "STOP 2단계"; exit 1; }
  S="_$V"; fi
HF_HUB_OFFLINE=1 $PY -X utf8 score14.py --conds U8$S S1_r8_m0_8$S UC_r8_m0_8$S S1_r8_m0_mid$S UC_r8_m0_mid$S \
  --pairs S1_r8_m0_8$S:UC_r8_m0_8$S S1_r8_m0_mid$S:UC_r8_m0_mid$S S1_r8_m0_8$S:U8$S > /dev/null
echo "done chosen=$V"
