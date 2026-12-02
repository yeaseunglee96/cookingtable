"""리워드 판정기 시험: 판독 기록 글만 보고 레시피가 나오는 완결 영상인지 가리기 (S15P31E109-410). 정의는 preregistration.md.

  python judge.py plan              변형 기록을 만들고 줄 수만 센다(호출 없음) → runs/v1/plan.json
  python judge.py run [클립 ...]    클립 × 변형마다 Luna에 글만 보내 판정 → runs/v1/<클립>/<변형>/result.json
  python judge.py score             → runs/v1/results.json

402 실험 폴더의 코드(Luna 호출 loop.ask, 기록 줄 모양 dense.log_text)를 그대로 쓴다.
"""
from __future__ import annotations

import json
import pathlib
import random
import sys
from concurrent.futures import ThreadPoolExecutor

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
E402 = HERE.parents[1] / "boundary_detection/20261103_S15P31E109-402_feedback_loop"
sys.path.insert(0, str(E402))
import dense as D  # noqa: E402
import fill as F  # noqa: E402
import hybrid as H  # noqa: E402
import loop as L  # noqa: E402

OUT = HERE / "runs" / "v1"
PROMPT = (HERE / "prompt_reward.txt").read_text(encoding="utf-8")
VIDS = list(L.CLIPS) + H.D20 + F.D20C
READ = {**{v: E402 / "runs/dev10_v4_read3" for v in L.CLIPS}, **{v: E402 / "runs/dev20b_v4_read3" for v in H.D20},
        **{v: E402 / "runs/dev20c_v4_read3" for v in F.D20C}}
STEP = 3
SHORT = 60  # 이 길이(초) 미만은 짧은 클립으로 따로 본다
# 조리 동사: 음식을 손질·변형하는 판독. 이 줄을 빼면 "조리 장면이 잘려 나간 영상"이 된다.
COOK = {"cut", "peel", "tear", "grate", "stir", "mix", "whisk", "knead", "mash", "press_food", "flip", "coat", "season", "add",
        "pour", "wash_food", "soak", "drain", "heat", "scoop", "roll", "fold"}
VARIANTS = ("full", "head30", "mid30", "tail30", "nocook")
WORKERS = 6
BOOT = 2000


def length(v: str) -> int:
    return int(json.loads((READ[v] / v / "summary.json").read_text(encoding="utf-8"))["frames_available"])


def rows_of(v: str) -> list[dict]:
    return json.loads((READ[v] / v / "labels.json").read_text(encoding="utf-8"))


def rebase(rows: list[dict], renumber: bool = False) -> list[dict]:
    """잘라 낸 기록을 0초부터 다시 센다. renumber면 빈 곳 없이 3초 간격으로 다시 매긴다."""
    if not rows:
        return []
    t0 = int(rows[0]["t"])
    return [dict(r, t=(i * STEP if renumber else int(r["t"]) - t0)) for i, r in enumerate(rows)]


def variant(v: str, name: str) -> tuple[list[dict], int]:
    rows, n = rows_of(v), length(v)
    t = lambda r: int(r["t"])  # noqa: E731
    if name == "full":
        out = rows
    elif name == "head30":
        out = [r for r in rows if t(r) < 0.3 * n]
    elif name == "mid30":
        out = rebase([r for r in rows if 0.35 * n <= t(r) < 0.65 * n])
    elif name == "tail30":
        out = rebase([r for r in rows if t(r) >= 0.7 * n])
    elif name == "nocook":
        out = rebase([r for r in rows if r.get("verb") not in COOK], renumber=True)
    else:
        raise ValueError(name)
    if name == "full":
        return out, n
    return out, (int(out[-1]["t"]) + STEP if out else 0)


def plan() -> dict:
    res = {}
    for v in VIDS:
        full = rows_of(v)
        res[v] = dict(n=length(v), short=length(v) < SHORT, variants={})
        for name in VARIANTS:
            rows, n = variant(v, name)
            skip = None
            if not rows:
                skip = "빈 기록"
            elif name != "full" and len(rows) == len(full):
                skip = "원본과 같음"
            res[v]["variants"][name] = dict(rows=len(rows), n=n, skip=skip)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "plan.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    return res


def valid(x) -> bool:
    return (isinstance(x, dict) and isinstance(x.get("completeness"), (int, float)) and isinstance(x.get("extractable"), bool)
            and all(isinstance(x.get(k), bool) for k in ("prep", "cook", "finish")))


def run_one(v: str, name: str) -> dict | None:
    out = OUT / v / name
    if (out / "result.json").exists():
        return json.loads((out / "result.json").read_text(encoding="utf-8"))
    rows, n = variant(v, name)
    text = D.log_text(rows, n)
    prompt = PROMPT.replace("{LOG}", text).replace("{N}", str(n))
    recs, value = [], None
    for attempt in range(2):  # 답 형식이 틀리면 한 번 다시 묻는다
        value, rec = L.ask(out / f"call_try{attempt}", prompt, [])
        recs.append(rec)
        if valid(value):
            break
        if L.STOP.is_set():
            break
    ok = valid(value)
    res = dict(clip=v, variant=name, n=n, rows=len(rows), log_lines=text.count("\n") + 1, ok=ok, answer=value if ok else None,
               calls=recs)
    (out / "result.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(v, name, f"n={n}", "ok" if ok else "실패", (value or {}).get("completeness") if ok else "", flush=True)
    return res


def run(vids: list[str]) -> None:
    p = plan()
    jobs = [(v, name) for v in vids for name in VARIANTS if p[v]["variants"][name]["skip"] is None]
    random.Random(410).shuffle(jobs)  # 같은 클립의 변형이 몰려 나가지 않게
    print(f"호출 대상 {len(jobs)}개", flush=True)
    with ThreadPoolExecutor(WORKERS) as ex:
        list(ex.map(lambda j: run_one(*j), jobs))


# ---------- 채점 ----------

def auroc(pos: list[float], neg: list[float]) -> float | None:
    if not pos or not neg:
        return None
    p, q = np.asarray(pos, float)[:, None], np.asarray(neg, float)[None, :]
    return float(((p > q).sum() + 0.5 * (p == q).sum()) / (p.size * q.size))


def collect() -> dict:
    out = {}
    for v in VIDS:
        out[v] = {}
        for name in VARIANTS:
            f = OUT / v / name / "result.json"
            if f.exists():
                r = json.loads(f.read_text(encoding="utf-8"))
                if r["ok"]:
                    out[v][name] = r["answer"]
    return out


def group_stats(data: dict, vids: list[str], key: str, rng: np.random.Generator) -> dict:
    """key: completeness 점수. 원본=양성, 변형=음성."""
    def pooled(vs, which):
        pos = [data[v]["full"][key] for v in vs if "full" in data[v]]
        neg = [data[v][w][key] for v in vs for w in which if w in data[v]]
        return auroc(pos, neg)

    def paired(vs, w):
        d = [np.sign(data[v]["full"][key] - data[v][w][key]) for v in vs if "full" in data[v] and w in data[v]]
        return (float(np.mean([(x + 1) / 2 for x in d])), len(d)) if d else (None, 0)

    res = {}
    for label, which in [("pooled", VARIANTS[1:])] + [(w, (w,)) for w in VARIANTS[1:]]:
        point = pooled(vids, which)
        boots = []
        for _ in range(BOOT):
            vs = list(rng.choice(vids, len(vids), replace=True))
            a = pooled(vs, which)
            if a is not None:
                boots.append(a)
        res[label] = dict(auroc=point, ci95=[float(np.percentile(boots, 2.5)), float(np.percentile(boots, 97.5))] if boots else None)
        if label != "pooled":
            res[label]["paired_win"], res[label]["paired_n"] = paired(vids, label)
    res["extractable_rate"] = {w: _rate(data, vids, w, "extractable") for w in VARIANTS}
    res["stage_rate"] = {w: {s: _rate(data, vids, w, s) for s in ("prep", "cook", "finish")} for w in VARIANTS}
    res["completeness_mean"] = {w: _mean(data, vids, w, key) for w in VARIANTS}
    res["clips"] = len(vids)
    return res


def _rate(data, vids, w, k):
    xs = [bool(data[v][w][k]) for v in vids if w in data[v]]
    return dict(rate=float(np.mean(xs)) if xs else None, n=len(xs))


def _mean(data, vids, w, k):
    xs = [float(data[v][w][k]) for v in vids if w in data[v]]
    return dict(mean=float(np.mean(xs)) if xs else None, n=len(xs))


def cost() -> dict:
    calls = toks_in = toks_cached = toks_out = 0
    wait = 0.0
    for f in OUT.glob("*/*/call_try*/receipt.json"):
        r = json.loads(f.read_text(encoding="utf-8"))
        calls += 1
        wait += r.get("elapsed_s") or 0
        u = r.get("usage") or {}
        toks_in += u.get("input_tokens", 0)
        toks_cached += u.get("cached_input_tokens", 0)
        toks_out += u.get("output_tokens", 0)
    return dict(calls=calls, input_tokens=toks_in, cached_input_tokens=toks_cached, output_tokens=toks_out,
                model_wait_s=round(wait, 1), requested_model=L.MODEL)


def score() -> dict:
    p = json.loads((OUT / "plan.json").read_text(encoding="utf-8"))
    data = collect()
    groups = {"long": [v for v in VIDS if not p[v]["short"]], "short": [v for v in VIDS if p[v]["short"]], "all": list(VIDS)}
    res = dict(groups={g: group_stats(data, vs, "completeness", np.random.default_rng(0)) for g, vs in groups.items()},
               failed=[(v, w) for v in VIDS for w in VARIANTS if p[v]["variants"][w]["skip"] is None and w not in data[v]],
               skipped=[(v, w, p[v]["variants"][w]["skip"]) for v in VIDS for w in VARIANTS if p[v]["variants"][w]["skip"]],
               cost=cost())
    (OUT / "results.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    return res


def posthoc() -> dict:
    """사전 등록에 없던 사후 분석(결과를 본 뒤 추가). 긴 클립만. → runs/v1/posthoc.json"""
    p = json.loads((OUT / "plan.json").read_text(encoding="utf-8"))
    data = collect()
    vids = [v for v in VIDS if not p[v]["short"]]
    three = lambda x: bool(x["prep"] and x["cook"] and x["finish"])  # noqa: E731
    res = dict(note="사후 분석: 사전 등록 판단에 쓰지 않는다", clips=len(vids), by_variant={})
    for w in VARIANTS:
        xs = [data[v][w] for v in vids if w in data[v]]
        res["by_variant"][w] = dict(n=len(xs), three_stages=float(np.mean([three(x) for x in xs])),
                                    completeness_ge50=float(np.mean([x["completeness"] >= 50 for x in xs])),
                                    dish_named=float(np.mean([str(x.get("dish", "")).lower() != "unknown" for x in xs])))
    pos = [int(three(data[v]["full"])) for v in vids]
    neg = [int(three(data[v][w])) for v in vids for w in VARIANTS[1:] if w in data[v]]
    res["three_stages_auroc"] = auroc(pos, neg)
    full = [data[v]["full"]["completeness"] for v in vids]
    for thr in (40, 50):
        res[f"rule_completeness_ge{thr}"] = dict(
            full_pass=float(np.mean([x >= thr for x in full])),
            variant_pass=float(np.mean([data[v][w]["completeness"] >= thr for v in vids for w in VARIANTS[1:] if w in data[v]])))
    (OUT / "posthoc.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    return res


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "posthoc":
        print(json.dumps(posthoc(), ensure_ascii=False, indent=1))
        sys.exit()
    cmd = sys.argv[1] if len(sys.argv) > 1 else "plan"
    if cmd == "plan":
        pl = plan()
        print("호출 대상", sum(1 for v in pl for w in VARIANTS if pl[v]["variants"][w]["skip"] is None),
              "짧은 클립", sum(pl[v]["short"] for v in pl))
        for v in pl:
            sk = {w: x["skip"] for w, x in pl[v]["variants"].items() if x["skip"]}
            if sk:
                print(v, pl[v]["n"], sk)
    elif cmd == "run":
        run(sys.argv[2:] or VIDS)
    elif cmd == "score":
        print(json.dumps(score(), ensure_ascii=False, indent=1))
