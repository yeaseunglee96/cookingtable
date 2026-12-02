"""이 실험 스크립트들이 같이 쓰는 경로.

코드는 이 폴더에 있다. LFS 입력(Dataset 원본 영상, -128 AI100 특징 npz)은 LFS 객체가 받아진 체크아웃(DATA_ROOT,
기본은 이 저장소)에서 읽는다. !167(S15P31E109-193)은 master에 병합되지 않았으므로 고정 커밋의 폴더를
cache/m167로 내보내 그대로 import한다. 모델 API 호출 없음.
"""
import io
import os
import subprocess
import sys
import tarfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
DATA_ROOT = Path(os.environ.get('S275_DATA_ROOT', ROOT)).resolve()
CACHE = HERE / 'cache'
FEAT = CACHE / 'dev16_feat'
M167 = CACHE / 'm167'
M167_COMMIT = '5e4885e80d526de003366b0bfbeba37b204af89a'
M167_DIR = 'experiments/boundary_detection/20261028_S15P31E109-193_s1_context_f1'
E253 = ROOT / 'experiments/frame_sampling/20261027_S15P31E109-253_video_chunk_pipeline'
AI100 = 'experiments/boundary_detection/20261026_S15P31E109-200_ai100/runs'
VIDEOS = HERE / 'inputs/dev16.json'
RUN = HERE / 'runs' / os.environ.get('S275_RUN', '20261028_v1')


def workspace():
    """!167은 'S15P31E109/<경로>'를 WS 상수에 붙여 읽으므로 WS는 DATA_ROOT의 부모다."""
    assert DATA_ROOT.name == 'S15P31E109', f'!167 입력 경로는 S15P31E109/로 시작한다: {DATA_ROOT}'
    return DATA_ROOT.parent


def m167():
    """고정 커밋의 !167 폴더를 cache/m167에 한 번 내보내고 import 경로에 넣는다."""
    if not (M167 / 'bench.py').exists():
        r = subprocess.run(['git', '-C', str(ROOT), 'archive', M167_COMMIT, M167_DIR], capture_output=True)
        if r.returncode:
            sys.exit(f'{M167_COMMIT[:9]} 없음: git fetch origin exp/S15P31E109-193-s1-context-f1-20261028 후 다시 실행\n'
                     + r.stderr.decode(errors='replace'))
        with tarfile.open(fileobj=io.BytesIO(r.stdout)) as t:
            for m in t.getmembers():
                if m.isfile():
                    dst = M167 / m.name[len(M167_DIR) + 1:]
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    dst.write_bytes(t.extractfile(m).read())
    if str(M167) not in sys.path:
        sys.path.insert(0, str(M167))
