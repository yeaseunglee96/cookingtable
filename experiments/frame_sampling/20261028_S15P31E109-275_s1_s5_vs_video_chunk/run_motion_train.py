"""!167 extract_motion.py를 그대로 import하고 저장소 경로(WS)만 이 PC로 바꿔 학습 클립 65개의 4fps 움직임 특징을 만든다.
출력: cache/m167/data/motion/<clip>.npz (Git 제외). 모델 API 호출 없음."""
import sys
import paths
paths.m167()
import extract_motion as em
em.WS = paths.workspace()
em.AUDIT = paths.DATA_ROOT / paths.AI100 / 'input_audit_v1/clips.json'
sys.argv = ['x', '6']
em.main()
