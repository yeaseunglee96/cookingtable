"""S15P31E109-275 실행 진입점. 단계 이름을 받아 같은 폴더의 스크립트를 순서대로 실행한다. 모델 API 호출 없음.

  python run.py motion    학습 클립 65개 4fps 움직임 특징 (!167 extract_motion, cache/m167/data/motion)
  python run.py repro     !167 S5 A·B 교차검증 재현 → runs/<실행ID>/repro_s5.json
  python run.py features  16편 임베딩·차이·움직임 특징 → cache/dev16_feat/
  python run.py apply     S5를 34원본으로 학습해 16편에 적용 → runs/<실행ID>/apply_dev16.json
  python run.py score     -253 채점으로 비교표 → runs/<실행ID>/score_dev16.json, score.txt
  python run.py all       위 다섯 단계

환경변수: S275_DATA_ROOT(LFS 입력이 있는 체크아웃, 기본 이 저장소), S275_RUN(실행ID, 기본 20261028_v1).
"""
import runpy
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
STEPS = {'motion': 'run_motion_train.py', 'repro': 'run_bench_repro.py', 'features': 'extract_dev16.py',
         'apply': 'apply_dev16.py', 'score': 'score_dev16.py'}

if __name__ == '__main__':
    if len(sys.argv) != 2 or sys.argv[1] not in [*STEPS, 'all']:
        sys.exit(__doc__)
    sys.path.insert(0, str(HERE))
    for step in (STEPS if sys.argv[1] == 'all' else [sys.argv[1]]):
        print(f'== {step}', flush=True)
        runpy.run_path(str(HERE / STEPS[step]), run_name='__main__')
