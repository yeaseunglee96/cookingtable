"""S15P31E109-399 J: 오라클 판독(사전 등록 J). S1 지점 대신 정답 경계 자리를 넣으면 같은 장수 균등 간격을 이기는가.

prep : dev 12클립(selections/subset_C.json) 앞 120초. 오라클 지점 = 정답 구간 시작 시각(첫 구간 제외, 마스크 무시 — 완벽한 S1 가정).
       O_m3_10   = 오라클 지점 ±3초 + 10초 안전(S1 주변 판독과 같은 규칙)
       U_O_m3_10 = O_m3_10과 같은 장수 균등 간격
       O_fill    = 오라클 지점 ±1초 + 나머지를 균등 간격으로 채워 S1b(S1 주변 판독)와 같은 장수
                   (±1초가 장수보다 많은 짧은 클립은 그 안에서 균등하게 줄임 — J-1에서 처음 생김, dev 12클립에는 해당 없음)
eval : dev D~H 공통 마스크로 채점, 비교 상대 C1b·S1b·C0는 dev_B·dev_A 판독 재사용 → runs/dev_O/{compare.csv, verdict.json}
실행: python oracle.py prep → read_luna.py(--run dev_O) → python oracle.py eval
J-1(확대): python oracle.py prep dev59|test → read_luna.py(--run dev_O | --run test) → python oracle.py eval dev59|test
  dev59 = dev 59클립 전부(비교 상대 dev_A·dev_B), test = test 70클립(비교 상대 runs/test, O_fill 장수 = S1m3_10).
  결과: dev59 → runs/dev_O/{compare_59.csv, verdict_59.json}, test → runs/test/{oracle_compare.csv, oracle_verdict.json}
"""
import csv
import json
import random
import sys

from coverage import load_clips, around, safety, uniform
from analysis_d import HERE, keep, segs_of, bounds_from_segs, tally, match_boundaries

SEL = HERE / "selections" / "oracle"
OUT = HERE / "runs" / "dev_O"
B, SEED = 2000, 20261103
DEV = dict(full=("dev_A", "full"), s1=("dev_B", "S1b"), uni=("dev_B", "C1b"), o=("dev_O", ""), s1sel="S1b.json", sel=SEL)
TEST = dict(full=("test", "full"), s1=("test", "S1m3_10"), uni=("test", "U_S1m3_10"), o=("test", ""), s1sel="test/S1m3_10.json",
            sel=HERE / "selections" / "test")
MODE = {"dev12": DEV, "dev59": DEV, "test": TEST}
OUTS = {"dev12": (OUT, "compare.csv", "verdict.json"), "dev59": (OUT, "compare_59.csv", "verdict_59.json"),
        "test": (HERE / "runs" / "test", "oracle_compare.csv", "oracle_verdict.json")}


def conds(mode):
    m = MODE[mode]
    o = lambda nm: (m["o"][0], f"480p_b64_{nm}")
    return [("1fps 전체 판독", m["full"][0], f"480p_b64_{m['full'][1]}"), ("S1 주변 판독", m["s1"][0], f"480p_b64_{m['s1'][1]}"),
            ("균등 간격 대조군 A", m["uni"][0], f"480p_b64_{m['uni'][1]}"), ("오라클 같은 장수", *o("O_fill")),
            ("오라클 같은 규칙", *o("O_m3_10")), ("오라클 같은 규칙의 균등 간격", *o("U_O_m3_10"))]


def clips(mode="dev12"):
    split = "test" if mode == "test" else "dev"
    sub = set(json.loads((HERE / "selections/subset_C.json").read_text())) if mode == "dev12" else None
    return {c["key"]: c for c in load_clips() if c["split"] == split and (sub is None or c["key"] in sub)}


def fill(base, n, target):
    if len(base) > target:  # 짧은 클립: 정답 경계 ±1초가 장수보다 많으면 그 안에서 균등하게 줄인다
        b = sorted(base)
        return {b[round(i * (len(b) - 1) / (target - 1))] for i in range(target)} if target > 1 else {b[len(b) // 2]}
    rest = [t for t in range(n) if t not in base]
    k = target - len(base)
    pick = {rest[round(i * (len(rest) - 1) / (k - 1))] for i in range(k)} if k > 1 else ({rest[len(rest) // 2]} if k == 1 else set())
    return base | pick


def prep(mode="dev12"):
    m = MODE[mode]
    m["sel"].mkdir(parents=True, exist_ok=True)
    s1b = json.loads((HERE / "selections" / m["s1sel"]).read_text())
    sels = {"O_m3_10": {}, "U_O_m3_10": {}, "O_fill": {}}
    for k, c in sorted(clips(mode).items()):
        n = c["n"]
        o = [s for s, _, _ in c["segs"][1:] if 0 < s < n]
        a = around(o, 3, n) | safety("10", o, n)
        sels["O_m3_10"][k] = sorted(a)
        sels["U_O_m3_10"][k] = sorted(uniform(n, len(a)))
        sels["O_fill"][k] = sorted(fill(around(o, 1, n), n, len(s1b[k])))
        assert len(sels["O_fill"][k]) == len(s1b[k])
    secs = sum(c["n"] for c in clips(mode).values())
    for nm, s in sels.items():
        (m["sel"] / f"{nm}.json").write_text(json.dumps(s), encoding="utf-8")
    print({nm: round(100 * sum(len(v) for v in s.values()) / secs, 1) for nm, s in sels.items()})


def evaluate(mode="dev12"):
    CONDS = conds(mode)
    cl = clips(mode)
    keys = sorted(cl)
    gt = {k: [b for b, _ in cl[k]["gt"] if keep(b, cl[k])] for k in keys}
    pred = {nm: {k: bounds_from_segs(segs_of(HERE / "runs" / run / k / f / "segments.json"), cl[k]) for k in keys} for nm, run, f in CONDS}

    def stats(nm, ks):
        p = pred[nm]
        g = tally([(p[k], gt[k], cl[k]["n"]) for k in ks])
        tp = sum(len(match_boundaries(p[k], gt[k], 3)) for k in ks)
        short = [(k, s) for k in ks for s, e, _ in cl[k]["segs"][1:] if e - s < 5 and keep(s, cl[k])]
        hits = {k: {r for _, r in match_boundaries(p[k], gt[k], 3)} for k in ks}
        return dict(F1cm=g["F1_cm"], F1raw=g["F1"], recall=tp / g["ref"], precision=tp / g["pred"] if g["pred"] else 0,
                    short=sum(s in hits[k] for k, s in short) / len(short) if short else 0)

    rows = []
    for nm, run, f in CONDS:
        rec = [json.loads((HERE / "runs" / run / k / f / "receipt.json").read_text(encoding="utf-8")) for k in keys]
        secs = sum(cl[k]["n"] for k in keys)
        s = stats(nm, keys)
        rows.append(dict(condition=nm, frames_pct=round(100 * sum(r["frames"] for r in rec) / secs, 1),
                         input_tokens_per_min=round(sum(r["input_tokens"] for r in rec) / (secs / 60)),
                         **{m: round(v, 3) for m, v in s.items()}, gt_boundaries=sum(len(gt[k]) for k in keys), pred=sum(len(pred[nm][k]) for k in keys)))
    out_dir, f_cmp, f_ver = OUTS[mode]
    with (out_dir / f_cmp).open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    rng = random.Random(SEED)
    samples = [[rng.choice(keys) for _ in keys] for _ in range(B)]
    out = {}
    for a, b in (("오라클 같은 규칙", "오라클 같은 규칙의 균등 간격"), ("오라클 같은 장수", "균등 간격 대조군 A"), ("오라클 같은 장수", "S1 주변 판독")):
        sa, sb = stats(a, keys), stats(b, keys)
        d = {m: round(sa[m] - sb[m], 3) for m in ("F1cm", "F1raw", "recall", "short")}
        ci = {}
        for m in d:
            v = sorted(stats(a, s)[m] - stats(b, s)[m] for s in samples)
            ci[m] = [round(v[int(0.025 * B)], 3), round(v[int(0.975 * B) - 1], 3)]
        m3 = [d[m] for m in ("F1cm", "recall", "short")]
        v = "오라클 이득" if all(x > 0.03 for x in m3) else "오라클 손해" if all(x < -0.03 for x in m3) else "구별 안 됨"
        out[f"{a} − {b}"] = dict(diff=d, ci95=ci, verdict=v)
    (out_dir / f_ver).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    for r in rows:
        print(r)
    print(json.dumps(out, ensure_ascii=False))


if __name__ == "__main__":
    {"prep": prep, "eval": evaluate}[sys.argv[1]](*sys.argv[2:])
