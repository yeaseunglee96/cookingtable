"""고정된 판독 로그로 구간 묶기·한국어 이름만 다시 돌린다(같은 판독 → 묶기만 비교).
입력: 운영 모델(793 학습 FP8)이 23편에서 낸 판독(793 run2 trained_fp8/seq/*.json의 readings·n_frames·seconds·every).
모델: 127.0.0.1:8100의 vLLM(이름 q27). 앱과 같은 흐름(4-7 app_flow.after_read: 절반 규칙 → 묶기 지시문 → 한국어 지시문),
4-7 run_pod.py와 같은 생성 설정(temperature 0, seed 0, 생각 끔, max_tokens 16000).
python group_fixed.py <판독 폴더> <출력 폴더>
"""
import json, pathlib, sys, time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import app_flow  # noqa: E402
from run_pod import chat_fn  # noqa: E402


def main():
    src, out = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    ask = chat_fn(8100, "q27", max_tokens=16000)
    for f in sorted(src.glob("*.json")):
        p = out / f.name
        if p.exists():
            continue
        r = json.loads(f.read_text(encoding="utf-8"))
        rows = r.get("readings") or []
        calls = []; t0 = time.time()
        res = app_flow.after_read(ask, rows, r["n_frames"], r["seconds"], r["every"], calls)
        res.update(calls=calls, n_frames=r["n_frames"], seconds=r["seconds"], every=r["every"], video=f.stem, readings_from=str(f),
                   started=t0, ended=time.time(), complete=app_flow.complete(res))
        p.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f.stem, res.get("state"), len(res.get("recipe") or []), round(time.time() - t0, 1), flush=True)


if __name__ == "__main__":
    main()
