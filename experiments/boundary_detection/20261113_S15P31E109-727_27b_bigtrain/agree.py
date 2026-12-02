"""마디 4-20 채점 (ㄴ): 잠근 59클립에서 모델이 지금 앱 방식(Sonnet)과 같은 초에 같은 재료를 적은 비율. 정의는 PREREG.md 4절(고정).

초마다 이름 = 4-7 score.per_second(rows, n, "object"). 판독 실패는 rows = [] (모든 초가 빈 이름).
분모 = Sonnet 이름(정규화)이 빈칸·none·other가 아닌 초. 맞음 = 모델 이름이 같거나, 둘 다 비지 않았고 한쪽 낱말 집합이 다른 쪽에 모두 들어 있음.
python agree.py <locked manifest.json> <Sonnet 판독 폴더(<id>_o0.json)> name=<모델 판독 폴더(<id>.json)> [name=...] --out <json> [--ref name]
"""
import argparse, json, pathlib, random, re, sys

ME = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ME.parent / "20261112_S15P31E109-701_apifree_pipeline" / "pod"))
import app_flow  # noqa: E402

SEED = 20261111
EMPTY = {"", "none", "other"}


def per_second(rows, n, field="object"):   # 4-7 score.py per_second 그대로(score.py는 from_697 등을 읽어 따로 옮김)
    rd = sorted(((app_flow._as_int(r.get("t")), str(r.get(field, "") or "").strip().lower()) for r in rows), key=lambda x: x[0])
    arr = [""] * n; j = 0
    for t in range(n):
        while j + 1 < len(rd) and rd[j + 1][0] <= t:
            j += 1
        arr[t] = rd[j][1] if rd else ""
    return arr


def sing(w):
    if w.endswith("ies") and len(w) > 4:
        return w[:-3] + "y"
    if w.endswith(("oes", "shes", "ches", "xes", "sses")):
        return w[:-2]
    if len(w) >= 4 and w.endswith("s") and not w.endswith("ss"):
        return w[:-1]
    return w


def norm(s):
    s = re.sub(r"[_\-/,]", " ", (s or "").strip().lower())
    return " ".join(sing(w) for w in s.split())


def same(a, b):
    a, b = norm(a), norm(b)
    if a in EMPTY or b in EMPTY:
        return False
    if a == b:
        return True
    A, B = set(a.split()), set(b.split())
    return A <= B or B <= A


def clip_tally(sonnet_rows, model_rows, n):
    S, M = per_second(sonnet_rows, n), per_second(model_rows, n)
    hit = den = e_den = e_hit = 0
    for s, m in zip(S, M):
        if norm(s) in EMPTY:
            e_den += 1; e_hit += norm(m) in EMPTY
        else:
            den += 1; hit += same(s, m)
    return hit, den, e_hit, e_den


def boot(Ta, Tb, ids):
    rng = random.Random(SEED); diffs = []
    for _ in range(2000):
        smp = [rng.choice(ids) for _ in ids]
        d = sum(Ta[i][1] for i in smp)
        diffs.append((sum(Ta[i][0] for i in smp) - sum(Tb[i][0] for i in smp)) / d if d else 0.0)
    diffs.sort()
    return [diffs[49], diffs[1949]]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("manifest"); ap.add_argument("sonnet"); ap.add_argument("models", nargs="+"); ap.add_argument("--out", required=True)
    a = ap.parse_args()
    man = json.loads(pathlib.Path(a.manifest).read_text(encoding="utf-8"))["clips"]
    ids = sorted(man)
    son = {}
    for i in ids:
        p = pathlib.Path(a.sonnet) / f"{i}_o0.json"
        son[i] = json.loads(p.read_text(encoding="utf-8"))["rows"] if p.exists() else None
    missing_sonnet = [i for i in ids if son[i] is None]
    ids = [i for i in ids if son[i] is not None]
    res = dict(definition="PREREG.md 4절 (ㄴ)", clips=len(ids), missing_sonnet=missing_sonnet, models={})
    T = {}
    for spec in a.models:
        name, d = spec.split("=", 1)
        Tm, fails, absent = {}, 0, 0
        for i in ids:
            p = pathlib.Path(d) / f"{i}.json"
            if p.exists():
                r = json.loads(p.read_text(encoding="utf-8")); rows = r.get("rows") or []; fails += not r.get("ok")
            else:
                rows = []; absent += 1
            Tm[i] = clip_tally(son[i], rows, man[i]["seconds"])
        T[name] = Tm
        x = dict(hit=sum(v[0] for v in Tm.values()), den=sum(v[1] for v in Tm.values()), read_failed=fails, absent=absent,
                 empty_agree=sum(v[2] for v in Tm.values()) / max(1, sum(v[3] for v in Tm.values())))
        x["value"] = x["hit"] / x["den"] if x["den"] else None
        by = {}
        for i in ids:
            for key in (man[i].get("locked_set"), man[i].get("source_group")):
                b = by.setdefault(key, [0, 0, 0]); b[0] += Tm[i][0]; b[1] += Tm[i][1]; b[2] += 1
        x["by_group"] = {k: dict(hit=v[0], den=v[1], clips=v[2], value=v[0] / v[1] if v[1] else None) for k, v in by.items()}
        x["per_clip"] = {i: dict(hit=Tm[i][0], den=Tm[i][1], group=man[i].get("source_group"), set=man[i].get("locked_set")) for i in ids}
        res["models"][name] = x
        print(name, "값", round(x["value"], 4) if x["value"] is not None else None, x["hit"], "/", x["den"], "실패", fails, "없음", absent, flush=True)
    names = list(T)
    res["diffs"] = {f"{p}_minus_{q}": dict(diff=res["models"][p]["value"] - res["models"][q]["value"], ci95=boot(T[p], T[q], ids))
                    for p in names for q in names if p != q}
    pathlib.Path(a.out).write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    for k, v in res["diffs"].items():
        print(k, round(v["diff"], 4), [round(x, 4) for x in v["ci95"]])


if __name__ == "__main__":
    main()
