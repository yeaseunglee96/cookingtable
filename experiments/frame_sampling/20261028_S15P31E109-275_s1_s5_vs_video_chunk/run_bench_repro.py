"""!167 bench.py를 그대로 import해 S5(A)·S5p90(B) 교차검증을 이 PC에서 재현한다. WS만 이 PC로 바꾼다. API 호출 없음.
!167은 cache/m167/runs/repro_s5.json에 쓰고, 이 스크립트가 runs/<실행ID>/로 복사한다."""
import shutil
import paths
paths.m167()
import bench
bench.WS = paths.workspace()
bench.NATIVE = paths.DATA_ROOT / paths.AI100 / 'native_extension_union_v1/predictions.json'
bench.run('primary', ['S5_hgb_pca_motion', 'S5p90_hgb_motion_precision90'], 'repro_s5')
paths.RUN.mkdir(parents=True, exist_ok=True)
shutil.copyfile(paths.M167 / 'runs/repro_s5.json', paths.RUN / 'repro_s5.json')
