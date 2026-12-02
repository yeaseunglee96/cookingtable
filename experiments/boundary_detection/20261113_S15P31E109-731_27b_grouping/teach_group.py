"""1단계 정답 만들기: 마디 4-15의 학습 클립 65개마다, 4-15가 이미 받은 Sonnet 판독 줄(어긋남 0)을 입력으로
앱의 단계 묶기·한국어 이름 호출을 Sonnet에 부른다(PREREG.md 4절·"1단계 고정").

앱 흐름은 4-7 app_flow.after_read 그대로(절반 규칙 → logText → 묶기 지시문 → 한국어 지시문, {DISH}="unknown"),
모델 호출은 4-7 run_c.sonnet 그대로(구독 로그인 `claude -p --model claude-sonnet-5-5 --effort medium`, 자식 환경에서 유료 API 키를 지움, 도구 끔).
묶기가 실패하면(답 없음·단계 0개) 한 번만 다시 부른다. 끝난 클립은 건너뛴다. out/STOP이 있으면 새 호출을 시작하지 않는다.
python teach_group.py [--workers 4]   → runs/20261113_run1/teacher_group/<clip>.json
"""
import argparse, concurrent.futures as cf, json, pathlib, sys, time

ME = pathlib.Path(__file__).resolve().parent
P701 = ME.parent / "20261112_S15P31E109-701_apifree_pipeline"
P716 = ME.parent / "20261112_S15P31E109-716_27b_sonnet_distill" / "runs/20261112_run1"
sys.path.insert(0, str(P701)); sys.path.insert(0, str(P701 / "pod"))
import app_flow as A  # noqa: E402
import run_c  # noqa: E402

OUT = ME / "runs/20261113_run1/teacher_group"
MAX_CALLS = 200


def one(cid, ent, counter):
    p = OUT / f"{cid}.json"
    if p.exists() or (OUT / "STOP").exists():
        return
    t = json.loads((P716 / "teacher" / f"{cid}_o0.json").read_text(encoding="utf-8"))
    tries = []
    for k in range(2):
        if counter["n"] + 2 > MAX_CALLS:
            break
        calls = []; s = time.time()
        res = A.after_read(run_c.sonnet, t["rows"], len(t["times"]), ent["seconds"], t["every"], calls)
        counter["n"] += len(calls)
        tries.append(dict(res=res, calls=calls, started=s, ended=time.time()))
        if res.get("state") != "unread" and res.get("recipe"):
            break
        if res.get("state") == "unread":
            break
    last = tries[-1]["res"] if tries else {}
    r = dict(clip=cid, seconds=ent["seconds"], every=t["every"], n_frames=len(t["times"]), n_rows=len(t["rows"]), teacher_ok=t["ok"],
             state=last.get("state"), recipe=last.get("recipe"), ko=last.get("ko"), complete=A.complete(last) if last else False,
             tries=[dict(calls=x["calls"], state=x["res"].get("state"), started=x["started"], ended=x["ended"]) for x in tries])
    p.write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")
    print(cid, r["state"], len(r["recipe"] or []), len(r["ko"] or []), len(tries), counter["n"], flush=True)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args(); OUT.mkdir(parents=True, exist_ok=True)
    man = json.loads((P716 / "train_manifest.json").read_text(encoding="utf-8"))["clips"]
    counter = dict(n=sum(sum(len(t["calls"]) for t in json.loads(f.read_text(encoding="utf-8"))["tries"]) for f in OUT.glob("*.json")))
    with cf.ThreadPoolExecutor(a.workers) as ex:
        list(ex.map(lambda c: one(c, man[c], counter), sorted(man)))
    print("calls", counter["n"])


if __name__ == "__main__":
    main()
