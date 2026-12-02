"""마디 4-24(S15P31E109-759): 701 run_pod.py를 고치지 않고 불러 (나) 27B 길을 돌린다. 바꾸는 것은 판독 요청의 max_tokens 하나(16000 → 32000)다.
1초 간격이면 판독 줄이 3배라서다. 온도 0, seed 0, 생각 끔, 앱 지시문 4개, 묶음 사진, 절반 규칙, 단계 묶기·한국어 흐름은 app_flow 그대로다.
python run1s.py --data <prep 출력 폴더> --out <결과 폴더> [--max-tokens 32000]   (단계는 seq만: 영상을 한 편씩)
"""
import argparse, pathlib, sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import app_flow  # noqa: E402
import run_pod  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True); ap.add_argument("--out", required=True); ap.add_argument("--max-tokens", type=int, default=32000)
    a = ap.parse_args()

    def path_b(v, data, key):
        m, fr = run_pod.load(data, v)
        ask = run_pod.chat_fn(8100, "q27", max_tokens=a.max_tokens)
        return app_flow.app_flow(ask, ask, fr, m["seconds"], m["every"])

    run_pod.path_b = path_b   # run_pod.main()은 부를 때 모듈의 path_b를 찾는다
    sys.argv = [sys.argv[0], "--path", "b", "--data", a.data, "--out", a.out, "--phases", "seq"]
    run_pod.main()


if __name__ == "__main__":
    main()
