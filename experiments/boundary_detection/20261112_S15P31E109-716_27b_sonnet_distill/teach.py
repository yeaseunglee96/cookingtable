"""선생 답: 학습 영상의 묶음 사진을 지금 앱 방식의 판독 호출 그대로(claude-sonnet-5-5, effort medium, 같은 지시문)로 읽힌다.

마디 4-7 run_c.py의 sonnet()(구독 로그인 `claude -p`, 자식 환경에서 ANTHROPIC_API_KEY·ANTHROPIC_AUTH_TOKEN을 지움)과
app_flow.read_prompt()를 그대로 부른다. 판독 호출 한 번만 한다(단계 묶기·한국어는 부르지 않는다).
python teach.py <WORK> --offset 0 [--workers 4]
끝난 항목(<WORK>/teacher/<id>_o<o>.json)은 건너뛴다. <WORK>/teacher/STOP 파일이 있으면 새 호출을 시작하지 않는다.
"""
import argparse, concurrent.futures as cf, json, pathlib, sys, time

ME = pathlib.Path(__file__).resolve().parent
P701 = ME.parent / "20261112_S15P31E109-701_apifree_pipeline"
sys.path.insert(0, str(P701)); sys.path.insert(0, str(P701 / "pod"))
import app_flow as A  # noqa: E402
import run_c  # noqa: E402


def one(cid, o, ent, work, out):
    p = out / f"{cid}_o{o}.json"
    if p.exists() or (out / "STOP").exists():
        return
    x = ent["offsets"][str(o)]
    sh = [(work / "sheets" / f"{cid}_o{o}" / f"{k}.jpg").read_bytes() for k in range(x["n_sheets"])]
    calls = []; s = time.time()
    lab = A.call(run_c.sonnet, "read", sh, A.read_prompt(x["times"], len(sh), ent["every"]), calls)
    rows = A.rows_of(lab)
    r = dict(clip=cid, offset=o, every=ent["every"], times=x["times"], n_sheets=len(sh), rows=rows, n_rows=len(rows),
             ok=lab is not None, call=calls[0], started=s, ended=time.time())
    p.write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")
    print(cid, o, len(x["times"]), "→", len(rows), round(calls[0]["s"], 1), calls[0].get("meta", {}).get("cost_usd_list"), flush=True)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("work"); ap.add_argument("--offset", type=int, required=True); ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args(); work = pathlib.Path(a.work); out = work / "teacher"; out.mkdir(parents=True, exist_ok=True)
    man = json.loads((work / "manifest.json").read_text(encoding="utf-8"))["clips"]
    with cf.ThreadPoolExecutor(a.workers) as ex:
        list(ex.map(lambda c: one(c, a.offset, man[c], work, out), sorted(man)))


if __name__ == "__main__":
    main()
