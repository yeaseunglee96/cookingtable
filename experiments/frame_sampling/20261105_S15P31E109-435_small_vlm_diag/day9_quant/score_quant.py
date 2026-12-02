"""9일차 양자화 비교 채점 (S15P31E109-483, preregistration.md). 모델 호출 없음.

주 지표(엄격 규칙, day8 T3 cont_bounds 'A'): 이웃 3초 사진 쌍 중 하나라도 형식 실패·빈 라벨(not_visible 포함)이면 판단 불가,
앞 라벨로 덮지 않는다. 참조 F5 Luna 1초 by_d '8' 전체 경계를 분모에 둔다. ±2초 일대일 매칭.
민감도(주 지표 아님): fine.change_points 이월 규칙(실패·빈 라벨은 건너뛰고 앞 라벨과 비교).
짝 차이: 같은 크기 BF16 대 양자화, 반복 두 번의 평균 F1 차이. 원본 그룹 단위 짝 부트스트랩 5,000회(seed 0) 95% 구간.

  python day9_quant/score_quant.py --runs day9_quant/runs/pod
"""
import argparse, json, pathlib, random, sys
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "day8_gates"))
sys.path.insert(0, str(HERE.parent / "day4_e2e"))
from score_gates import cont_bounds, load  # noqa: E402
import fine as F  # noqa: E402
L = F.L
PAIRS = [("2b_fp8", "2b_bf16"), ("27b_int4", "27b_bf16"), ("27b_bf16", "2b_bf16"), ("27b_int4", "2b_bf16"), ("27b_int4", "2b_fp8")]
DELTA, FAIL_ABS, FAIL_INC = 0.02, 0.01, 0.003


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--runs", required=True); a = ap.parse_args()
    R = pathlib.Path(a.runs)
    S = json.loads((HERE / "sample.json").read_text(encoding="utf-8"))
    man = json.loads((HERE.parent / "day8_gates/frames_manifest_dev.json").read_text(encoding="utf-8"))["clips"]
    refs = json.loads((F.F5 / "runs/ref/reference_boundaries.json").read_text(encoding="utf-8"))["clips"]
    out, per = {}, {}
    for f in sorted(R.glob("*_r[12].jsonl")):
        tag, rep = f.stem.rsplit("_", 1)
        by = {}
        for r in load(f):
            by.setdefault(r["clip"], []).append(r)
        tp = k = nr = und = emp = nf = 0; ctp = ck = 0; nv = fl = rows = 0; pc = {}
        for v in S["clips"]:
            n = man[v]["seconds"]; ref = refs[v]["by_d"]["8"]
            pred, _, u, e, m = cont_bounds(by.get(v, []), n, "A")
            mt = L.match(pred, ref, 2.0); tp += mt; k += len(pred); nr += len(ref); und += u; emp += e; nf += m
            rr = sorted((x for r in by.get(v, []) for x in r["rows"]), key=lambda x: x["t"])
            cp = F.change_points(rr); ctp += L.match(cp, ref, 2.0); ck += len(cp)
            rows += len(rr); nv += sum(x.get("visibility") == "not_visible" for x in rr); fl += sum(x.get("visibility") == "failed" for x in rr)
            pc[v] = (mt, len(pred), len(ref))
        P, Rc, F1 = F.prf(tp, k, nr)
        recs = load(f)
        out.setdefault(tag, {})[rep] = dict(precision=P, recall=Rc, f1=F1, pred=k, ref=nr, missed=nr - tp, undecided_pairs=und,
            empty_or_failed=round(emp / nf, 4), not_visible_rows=round(nv / max(rows, 1), 4), failed_rows=round(fl / max(rows, 1), 4),
            failed_calls_first=sum(bool(r.get("retried")) for r in recs), failed_calls_final=sum(not r["ok"] for r in recs),
            out_tokens_mean=round(sum(r["ntok"] for r in recs) / len(recs), 1),
            carry_sensitivity=dict(zip(("precision", "recall", "f1"), F.prf(ctp, ck, nr))))
        per[(tag, rep)] = pc
    groups = {}
    for v in S["clips"]:
        groups.setdefault(S["group_of"][v], []).append(v)
    G = list(groups)
    def f1(tag, vs):
        xs = []
        for rep in ("r1", "r2"):
            if (tag, rep) in per:
                t = sum(per[(tag, rep)][v][0] for v in vs); k = sum(per[(tag, rep)][v][1] for v in vs); n = sum(per[(tag, rep)][v][2] for v in vs)
                xs.append(2 * t / (k + n) if k + n else 0)
        return sum(xs) / len(xs)
    rnd = random.Random(0); dec = {}
    for q, b in PAIRS:
        if q not in out or b not in out:
            continue
        allv = S["clips"]; d0 = f1(q, allv) - f1(b, allv); ds = []
        for _ in range(5000):
            vs = [v for g in (rnd.choice(G) for _ in G) for v in groups[g]]
            ds.append(f1(q, vs) - f1(b, vs))
        ds.sort(); lo, hi = ds[124], ds[4874]
        mean = lambda t, key: sum(out[t][r][key] for r in out[t]) / len(out[t])
        fq, fb = mean(q, "failed_rows"), mean(b, "failed_rows")
        ok = lo > -DELTA and mean(b, "precision") - mean(q, "precision") <= 0.02 and fq <= max(FAIL_ABS, fb) and fq - fb <= FAIL_INC
        dec[f"{q}_vs_{b}"] = dict(dF1=round(d0, 4), ci95=[round(lo, 4), round(hi, 4)], dP=round(mean(q, "precision") - mean(b, "precision"), 4),
                                  d_failed_rows=round(fq - fb, 4), d_not_visible=round(mean(q, "not_visible_rows") - mean(b, "not_visible_rows"), 4), noninferior=ok if "bf16" in b and q.split("_")[0] == b.split("_")[0] else None)
    out["_paired"] = dec
    (R / "score_quant.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
