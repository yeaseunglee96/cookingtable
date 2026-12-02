"""S15P31E109-371: 369의 S1(CLIP 변화 점수)을 그대로 돌리되 결과를 이 폴더 runs/에 쓴다. 모델 API 호출 없음(로컬 GPU).
프레임은 run_luna.py가 뽑은 local-data/ek100_work/frames_1fps_640/<클립>을 쓴다(먼저 판독 실행이나 추출이 필요).
실행: <venv>/python run_s1.py --selection selection_stable_dev.json
"""
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "20261101_S15P31E109-369_ek100_luna_seg"))
import s1_signals  # noqa: E402

s1_signals.HERE = HERE

if __name__ == "__main__":
    s1_signals.main()
