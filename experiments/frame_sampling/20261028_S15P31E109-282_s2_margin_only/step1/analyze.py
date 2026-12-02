import sys, csv, collections
from pathlib import Path
E = Path("experiments/frame_sampling/20261023_S15P31E109-180_s2_margin_safety_net"); sys.path.insert(0, str(E))
import common as C
def rd(p): return list(csv.DictReader(open(p, encoding="utf-8")))
def bset(run, cond, v): return [float(r["t_s"]) for r in rd(E/f"runs/{run}/boundaries/gemini/{cond}/{v}.csv")]
def sel(run, cond, v): return [(float(r["t_s"]), r["source"]) for r in rd(E/f"runs/{run}/selections/{cond}/{v}.csv")]
def reads(run, cond, v): return {float(r["t_s"]): C.label_norm(r["label"]) if r.get("status")=="ok" and r.get("label") else None for r in rd(E/f"reads/{run}/{cond}/{v}.csv")}
vids = [p.stem for p in (E/"runs/20261027_s2prop/boundaries/gemini/m1_n16_b0").glob("*.csv")]
out = []; tot = 0
for v in sorted(vids):
    gt = C.gt_boundaries(v); tot += len(gt)
    rows = rd(E/"inputs/gt_boundaries.csv"); lab = {float(r["t_s"]): (r["label_before"], r["label_after"]) for r in rows if r["video_id"] == v}
    s1 = C.s1_candidates(v)
    hit = lambda pred: {r for _, r in C.match(pred, gt, 5)}
    h1, h2 = hit(bset("20261027_s2prop","m1_n16_b0",v)), hit(bset("20261027_v1","m2_n8_b0",v))
    edges = sorted(gt)
    S = sel("20261027_s2prop","m1_n16_b0",v); R = reads("20261027_s2prop","m1_n16_b0",v)
    for g in sorted(set(h2) - set(h1)):
        i = edges.index(g); prev = edges[i-1] if i else 0.0; nxt = edges[i+1] if i+1 < len(edges) else None
        segL = g - prev; segR = (nxt - g) if nxt else None; short = min(x for x in (segL, segR) if x is not None)
        d = min((abs(c - g) for c in s1), default=None)
        left = [t for t, _ in S if prev <= t < g]; right = [t for t, _ in S if g <= t < (nxt or 1e9)]
        ok = lambda ts: [R.get(t) for t in ts if R.get(t)]
        if not left or not right: cause = "A 관측 없음(한쪽 구간에 선별 프레임 0)"
        else:
            l, r = ok(left)[-1:] , ok(right)[:1]
            if not l or not r: cause = "D 판독 실패"
            elif l[0] == r[0]: cause = "B 관측했으나 같은 라벨로 판독"
            else: cause = "C 경계는 만들었으나 ±5초 밖/짝 빼앗김"
        out.append(dict(video=v, t_s=g, short_side_s=round(short,1), under4=short < 4, s1_dist_s=None if d is None else round(d,1),
                        before=lab[g][0], after=lab[g][1], frames_left=len(left), frames_right=len(right), cause=cause))
w = csv.DictWriter(open(sys.argv[1], "w", newline="", encoding="utf-8"), fieldnames=list(out[0])); w.writeheader(); w.writerows(out)
print("gt", tot, "m2만 찾음", len(out))
c = collections.Counter(o["cause"] for o in out)
for k, n in sorted(c.items()): print(f"{k}: {n} ({n/len(out):.0%})")
print("4초 미만 구간 인접:", sum(o["under4"] for o in out))
ds = [o["s1_dist_s"] for o in out if o["s1_dist_s"] is not None]
for lo, hi in ((0,1.01),(1.01,2.01),(2.01,5),(5,1e9)): print(f"S1 거리 {lo}~{hi}: {sum(lo<=x<hi for x in ds)}")
rev = 0
for v in vids:
    gt = C.gt_boundaries(v); h1 = {r for _, r in C.match(bset('20261027_s2prop','m1_n16_b0',v), gt, 5)}; h2 = {r for _, r in C.match(bset('20261027_v1','m2_n8_b0',v), gt, 5)}; rev += len(h1 - h2)
print("반대(m1만 찾음):", rev)
