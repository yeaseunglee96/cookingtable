"""쇼츠 컷 목록: 앱 예시 분할 vs 판독 단계 (S15P31E109-417). 정의는 preregistration.md.

  python shorts.py plan              조건별 컷 목록 → runs/v1/plan.json (호출 없음)
  python shorts.py run [클립 ...]    쌍 비교·컷별 판정 → runs/v1/<클립>/
  python shorts.py score             → runs/v1/results.json

402(loop.ask·loop.frame448·r3 단계), 409(keyframe.candidates·pick_read), 410(요리 이름) 결과를 그대로 쓴다.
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
E409 = HERE.parent / "20261104_S15P31E109-409_step_keyframe"
E410 = HERE.parent / "20261104_S15P31E109-410_reward_judge"
sys.path[:0] = [str(E402), str(E409)]
import keyframe as K  # noqa: E402

L, D = K.L, K.D
OUT = HERE / "runs" / "v1"
PROMPT_PAIR = (HERE / "prompt_pair.txt").read_text(encoding="utf-8")
PROMPT_CUT = (E409 / "prompt_judge.txt").read_text(encoding="utf-8")
VIDS = K.VIDS
SEG = 2.6          # 컷 길이(ShortRender STEP, info 스타일)
MAX_STEPS = 10     # ShortRender.MAX_STEPS
PER_CALL = 60
WORKERS = 6
BOOT = 2000
SHORT = 60         # 이 길이(초) 미만은 짧은 클립으로 따로 본다
# 앱 domain.ts LABELS를 고정 영어로 옮긴 것(판독 단계 이름이 영어라 판정자가 언어로 고르지 않게)
APP_LABELS = ["Turn on the heat and preheat", "Prep and add ingredients", "Stir-fry and mix", "Add seasoning",
              "Boil or cook through", "Plate the dish"]
CONDS = ("app", "r3_pos60", "r3_read")
PAIRS = (("r3_read", "app"), ("r3_pos60", "app"))


def length(v: str) -> int:
    n = D.ref()[v]["n"]
    have = len(list((L.FRAMES / v).glob("*.jpg")))
    return min(n, have)


def app_steps(n: int) -> list[dict]:
    """앱 exampleSteps와 같은 규칙. 컷 시각은 keyTime(60%)."""
    k = 3 if n < 40 else 4 if n < 120 else 5 if n < 300 else 6
    picks = {3: [0, 2, 5], 4: [0, 1, 2, 5], 5: [0, 1, 2, 3, 5], 6: [0, 1, 2, 3, 4, 5]}[k]
    cuts = [n * i / k for i in range(k + 1)]
    return [dict(name=APP_LABELS[li], start=cuts[i], end=cuts[i + 1], t=cuts[i] + 0.6 * (cuts[i + 1] - cuts[i]))
            for i, li in enumerate(picks)]


def r3_steps(v: str, which: str) -> list[dict]:
    rows = K.candidates(v)
    if len(rows) > MAX_STEPS:  # 긴 10개를 남기고 시간 순서를 지킨다
        rows = sorted(sorted(rows, key=lambda r: -(r["end"] - r["start"]))[:MAX_STEPS], key=lambda r: r["start"])
    return [dict(name=r["name"], start=r["start"], end=r["end"], t=r["t"][which]) for r in rows]


def with_cuts(steps: list[dict], n: int) -> list[dict]:
    """앱 웹 숏폼과 같은 컷 구간 [a, a+SEG). 판정용 1초 프레임: 쌍 비교 3장, 컷별 판정 가운데 1장."""
    out = []
    for s in steps:
        a = max(s["start"], min(s["t"] - SEG / 2, s["end"] - SEG))
        a = max(0.0, a)
        f0 = min(int(a), n - 1)
        frames = sorted({min(f0 + j, n - 1) for j in range(3)})
        out.append(dict(s, a=round(a, 2), frames=frames, mid=min(int(a + SEG / 2), n - 1)))
    return out


def dish(v: str) -> str:
    f = E410 / "runs/v1" / v / "full/result.json"
    if f.exists():
        r = json.loads(f.read_text(encoding="utf-8"))
        if r.get("ok") and r["answer"].get("dish"):
            return str(r["answer"]["dish"])
    return "an unknown dish"


def plan() -> dict:
    res = {}
    for v in VIDS:
        n = length(v)
        res[v] = dict(n=n, dish=dish(v), shorts={"app": with_cuts(app_steps(n), n),
                                               "r3_pos60": with_cuts(r3_steps(v, "pos60"), n),
                                               "r3_read": with_cuts(r3_steps(v, "read"), n)})
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "plan.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    return res


# ---------- 판정 ----------

def valid_pair(x) -> bool:
    return (isinstance(x, dict) and x.get("prefer") in ("X", "Y", "same")
            and all(isinstance(x.get(k), (int, float)) for k in ("follow_x", "follow_y")))


def run_pair(v: str, p: dict, a: str, b: str, order: int) -> dict:
    out = OUT / v / f"pair_{a}_vs_{b}_o{order}"
    if (out / "result.json").exists():
        return json.loads((out / "result.json").read_text(encoding="utf-8"))
    X, Y = (a, b) if order == 0 else (b, a)
    lay, imgs = [], []
    for tag, cond in (("X", X), ("Y", Y)):
        cuts = p["shorts"][cond]
        for k, c in enumerate(cuts):
            for j, t in enumerate(c["frames"]):
                imgs.append(L.frame448(v, t))
                lay.append(f'Image {len(imgs)}: Short {tag}, cut {k + 1} of {len(cuts)}, frame {j + 1}/{len(c["frames"])}, caption "{c["name"]}"')
    prompt = PROMPT_PAIR.replace("{DISH}", p["dish"]).replace("{LAYOUT}", "\n".join(lay))
    recs, value = [], None
    for attempt in range(2):
        value, rec = L.ask(out / f"try{attempt}", prompt, imgs)
        recs.append(rec)
        if valid_pair(value) or L.STOP.is_set():
            break
    ok = valid_pair(value)
    winner = None
    if ok:
        winner = {"X": X, "Y": Y, "same": "same"}[value["prefer"]]
    res = dict(clip=v, a=a, b=b, order=order, X=X, Y=Y, images=len(imgs), ok=ok, answer=value if ok else None,
               winner=winner, follow={X: value["follow_x"], Y: value["follow_y"]} if ok else None, calls=recs)
    out.mkdir(parents=True, exist_ok=True)
    (out / "result.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    print(v, a, "vs", b, f"o{order}", winner, flush=True)
    return res


def run_cuts(v: str, p: dict) -> dict:
    out = OUT / v / "cuts"
    if (out / "result.json").exists():
        return json.loads((out / "result.json").read_text(encoding="utf-8"))
    items = sorted({(c["mid"], c["name"]) for cond in CONDS for c in p["shorts"][cond]})
    random.Random(f"417|{v}").shuffle(items)  # 조건 이름을 숨기고 섞는다
    judged, recs = {}, []
    for g in range(0, len(items), PER_CALL):
        part = items[g:g + PER_CALL]
        lay = [f'Image {k + 1}: step "{nm}"' for k, (_, nm) in enumerate(part)]
        imgs = [L.frame448(v, t) for t, _ in part]
        value = None
        for attempt in range(2):
            value, rec = L.ask(out / f"call{g // PER_CALL:02d}_try{attempt}", PROMPT_CUT.replace("{LAYOUT}", "\n".join(lay)), imgs)
            recs.append(rec)
            if (isinstance(value, dict) and isinstance(value.get("photos"), list)) or L.STOP.is_set():
                break
        for r in (value or {}).get("photos", []) if isinstance(value, dict) else []:
            if isinstance(r, dict) and isinstance(r.get("id"), (int, float)) and 1 <= int(r["id"]) <= len(part):
                t, nm = part[int(r["id"]) - 1]
                judged[f"{t}|{nm}"] = dict(shows=r.get("shows"), hands=r.get("hands"))
    res = dict(clip=v, items=len(items), judged=judged, calls=recs)
    out.mkdir(parents=True, exist_ok=True)
    (out / "result.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    print(v, f"컷 {len(items)} 판정 {len(judged)}", flush=True)
    return res


def run(vids: list[str]) -> None:
    P = plan()
    jobs = [("cuts", v) for v in vids] + [("pair", v, a, b, o) for v in vids for a, b in PAIRS for o in (0, 1)]
    random.Random(417).shuffle(jobs)

    def go(j):
        try:
            return run_cuts(j[1], P[j[1]]) if j[0] == "cuts" else run_pair(j[1], P[j[1]], *j[2:])
        except RuntimeError as e:  # quota/auth 중단
            print("중단", j, e, flush=True)

    print(f"작업 {len(jobs)}개", flush=True)
    with ThreadPoolExecutor(WORKERS) as ex:
        list(ex.map(go, jobs))


# ---------- 채점 ----------

def load(name: str) -> dict | None:
    f = OUT / name / "result.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else None


def pair_outcome(v: str, a: str, b: str) -> dict:
    rs = [load(f"{v}/pair_{a}_vs_{b}_o{o}") for o in (0, 1)]
    w = [r["winner"] if r and r["ok"] else None for r in rs]
    out = 1 if w == [a, a] else -1 if w == [b, b] else 0
    fol = [r["follow"][a] - r["follow"][b] for r in rs if r and r["ok"]]
    return dict(outcome=out, winners=w, missing=sum(x is None for x in w), consistent=w[0] is not None and w[0] == w[1],
                follow_diff=float(np.mean(fol)) if fol else None)


def boot(vals: list[float], rng, B=BOOT) -> list[float] | None:
    if not vals:
        return None
    x = np.asarray(vals, float)
    m = [x[rng.integers(0, len(x), len(x))].mean() for _ in range(B)]
    return [float(np.percentile(m, 2.5)), float(np.percentile(m, 97.5))]


def pair_stats(P, vids, a, b, rng) -> dict:
    o = {v: pair_outcome(v, a, b) for v in vids}
    net = [o[v]["outcome"] for v in vids]
    fd = [o[v]["follow_diff"] for v in vids if o[v]["follow_diff"] is not None]
    return dict(clips=len(vids), wins=net.count(1), losses=net.count(-1), ties=net.count(0), net=float(np.mean(net)) if net else None,
                net_ci95=boot(net, rng), follow_diff=float(np.mean(fd)) if fd else None, follow_diff_ci95=boot(fd, rng),
                order_consistent=float(np.mean([o[v]["consistent"] for v in vids])) if vids else None,
                missing_orders=sum(o[v]["missing"] for v in vids))


def cut_rows(P, v) -> dict:
    r = load(f"{v}/cuts")
    J = r["judged"] if r else {}
    out = {}
    for cond in CONDS:
        js = [J.get(f'{c["mid"]}|{c["name"]}') for c in P[v]["shorts"][cond]]
        js = [j for j in js if j]
        out[cond] = dict(n=len(js), yes=sum(j["shows"] == "yes" for j in js), hands=sum(j["hands"] is True for j in js))
    return out


def cut_stats(P, vids, rng) -> dict:
    R = {v: cut_rows(P, v) for v in vids}
    rate = {c: {k: sum(R[v][c][k] for v in vids) / max(1, sum(R[v][c]["n"] for v in vids)) for k in ("yes", "hands")} for c in CONDS}
    res = dict(rate=rate, n={c: sum(R[v][c]["n"] for v in vids) for c in CONDS})
    for a, b in (("r3_read", "app"), ("r3_read", "r3_pos60"), ("r3_pos60", "app")):
        for k in ("yes", "hands"):
            def diff(vs):
                na, nb = sum(R[v][a]["n"] for v in vs), sum(R[v][b]["n"] for v in vs)
                return sum(R[v][a][k] for v in vs) / max(1, na) - sum(R[v][b][k] for v in vs) / max(1, nb)
            bs = [diff(list(rng.choice(vids, len(vids)))) for _ in range(BOOT)]
            res[f"{a}-{b}_{k}"] = dict(diff=diff(vids), ci95=[float(np.percentile(bs, 2.5)), float(np.percentile(bs, 97.5))])
    return res


def cost() -> dict:
    n, tok, sec = 0, 0, 0.0
    for f in OUT.rglob("receipt.json"):
        r = json.loads(f.read_text(encoding="utf-8"))
        n += 1; sec += r.get("elapsed_s") or 0
        tok += ((r.get("usage") or {}).get("input_tokens") or 0)
    return dict(calls=n, input_tokens=tok, wait_s=round(sec, 1), model_requested=L.MODEL, model_actual="미확인(codex exec 이벤트에 없음)")


def score() -> dict:
    P = json.loads((OUT / "plan.json").read_text(encoding="utf-8"))
    rng = np.random.default_rng(417)
    groups = {"all": VIDS, "long": [v for v in VIDS if P[v]["n"] >= SHORT], "short": [v for v in VIDS if P[v]["n"] < SHORT],
              "same_count": [v for v in VIDS if len(P[v]["shorts"]["r3_read"]) == len(P[v]["shorts"]["app"])]}
    res = {"cuts_per_short": {c: float(np.median([len(P[v]["shorts"][c]) for v in VIDS])) for c in CONDS}}
    for g, vs in groups.items():
        res[g] = dict(clips=len(vs), pairs={f"{a}_vs_{b}": pair_stats(P, vs, a, b, rng) for a, b in PAIRS},
                      cuts=cut_stats(P, vs, rng) if vs else None)
    res["clips"] = {v: {f"{a}_vs_{b}": pair_outcome(v, a, b) for a, b in PAIRS} for v in VIDS}
    res["cost"] = cost()
    (OUT / "results.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    return res


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "plan"
    if cmd == "plan":
        p = plan()
        print(len(p), "클립", {c: sum(len(p[v]["shorts"][c]) for v in p) for c in CONDS})
    elif cmd == "run":
        run(sys.argv[2:] or VIDS)
    elif cmd == "score":
        r = score()
        print(json.dumps({g: r[g]["pairs"] for g in ("all", "long", "short", "same_count")}, ensure_ascii=False, indent=1))
        print(json.dumps(r["all"]["cuts"]["rate"], indent=1), r["cost"])
