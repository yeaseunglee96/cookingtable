"""S15P31E109-428: -399 read_luna.py를 그대로 써서 판독한다(Luna gpt-6-luna, reasoning medium, recipe-stage-events-v1 지시문).
고정: 480p, 64장 묶음(-399에서 고른 설정). 바꾸는 것은 보낼 초 목록뿐이다. 결과 경로만 이 폴더로 바꾼다.
실행: python run_read.py --split dev --clips <clip12> ... --conds U1 U3 ... [--run dev_pilot] [--workers 6]
산출: runs/<run>/<clip>/480p_b64_<조건>/ (call_###/{prompt.txt, events.jsonl, receipt.json, parsed.json}, segments.json, receipt.json)
"""
import argparse
import concurrent.futures as cf
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[0] / "20261103_S15P31E109-399_s2_ai100_s1margin"))
import read_luna  # noqa: E402

read_luna.HERE = HERE  # cache/·runs/·lean_instructions.txt를 이 폴더에서 찾게 한다
RES, BATCH = 480, 64


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", required=True)
    ap.add_argument("--clips", nargs="*")
    ap.add_argument("--conds", nargs="+", required=True)
    ap.add_argument("--run", required=True)
    ap.add_argument("--workers", type=int, default=6)
    a = ap.parse_args()
    sha = read_luna.code_sha()
    sels = {c: json.loads((HERE / "selections" / a.split / f"{c}.json").read_text()) for c in a.conds}
    clips = a.clips or sorted(next(iter(sels.values())))
    jobs = [(a.run, clip, RES, BATCH, name, sels[name][clip]) for clip in clips for name in a.conds if clip in sels[name]]
    empty = [(j[1], j[4]) for j in jobs if not j[5]]  # S1 후보가 0개인 2~7초 클립: 보낼 사진이 없어 판독하지 않는다
    for clip, name in empty:
        print(f"SKIP {clip} {name} 보낼 초 0", flush=True)
    jobs = [j for j in jobs if j[5]]
    stop = False
    with cf.ThreadPoolExecutor(a.workers) as ex:
        futs = [ex.submit(read_luna.run_condition, *j) for j in jobs]
        for fut in cf.as_completed(futs):
            s = fut.result()
            s["code_sha"] = sha
            p = HERE / "runs" / a.run / s["clip"] / f"{RES}p_b{BATCH}_{s['selection']}" / "receipt.json"
            p.write_text(json.dumps(s, ensure_ascii=False, indent=1), encoding="utf-8")
            print(f"DONE {s['clip']} {s['selection']} ok={s['ok_calls']}/{s['calls']} in={s['input_tokens']}", flush=True)
            if s["quota_stop"] and not stop:
                stop = True
                print("STOP: quota/auth", flush=True)
                for f in futs:
                    f.cancel()


if __name__ == "__main__":
    main()
