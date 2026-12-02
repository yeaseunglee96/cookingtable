"""포드 안: 잠근 59클립을 띄워 둔 모델(vLLM 8100, q27)에게 앱 판독 호출 한 번으로 읽힌다(PREREG 4절 (ㄴ)).
4-7 run_pod.chat_fn(8100, "q27", max_tokens=16000)·app_flow.call·read_prompt·rows_of를 그대로 쓴다. 외부 API를 부르지 않는다.
python read_locked.py <locked 폴더(manifest.json, sheets/<id>_o0/k.jpg)> <출력 폴더> [--workers 4]
"""
import argparse, concurrent.futures as cf, json, pathlib, sys, time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import app_flow as A  # noqa: E402
import run_pod  # noqa: E402


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("data"); ap.add_argument("out"); ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args(); data, out = pathlib.Path(a.data), pathlib.Path(a.out); out.mkdir(parents=True, exist_ok=True)
    man = json.loads((data / "manifest.json").read_text(encoding="utf-8"))["clips"]
    ask = run_pod.chat_fn(8100, "q27", max_tokens=16000)

    def one(cid):
        p = out / f"{cid}.json"
        if p.exists():
            return
        x = man[cid]["offsets"]["0"]
        sh = [(data / "sheets" / f"{cid}_o0" / f"{k}.jpg").read_bytes() for k in range(x["n_sheets"])]
        calls = []; s = time.time()
        lab = A.call(ask, "read", sh, A.read_prompt(x["times"], len(sh), man[cid]["every"]), calls)
        rows = A.rows_of(lab)
        p.write_text(json.dumps(dict(clip=cid, rows=rows, n_rows=len(rows), ok=lab is not None, call={k: v for k, v in calls[0].items() if k != "text"},
                                     text=calls[0].get("text"), started=s, ended=time.time()), ensure_ascii=False), encoding="utf-8")
        print(cid, len(x["times"]), "->", len(rows), calls[0]["s"], flush=True)

    t0 = time.time()
    with cf.ThreadPoolExecutor(a.workers) as ex:
        list(ex.map(one, sorted(man)))
    print("locked done", len(man), round(time.time() - t0, 1), flush=True)


if __name__ == "__main__":
    main()
