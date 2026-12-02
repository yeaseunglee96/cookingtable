"""마디 6-1 보조 분석(결과를 본 뒤 더함, 판정 규칙은 바꾸지 않음): 4-20 전부 141클립을 무작위로 71·70으로 1,000번 나눠,
"전부 − 절반" 대 "절반"의 축별 총변동거리가 우연히 나눠도 얼마나 나오는지(95번째 백분위)를 잰다. 모델 호출 없음.
python perm_baseline.py <tags.jsonl> <analysis.json>  (analysis.json에 perm 칸을 더함)
"""
import collections, json, random, sys
T = {}
for l in open(sys.argv[1], encoding="utf-8"):
    x = json.loads(l)
    if x["tags"]: T[x["clip"]] = x
full = [k for k, x in T.items() if "4-20전부" in x["used_in"]]
AX = ["cuisine", "viewpoint", "actions", "ingredients", "tools", "hands_visible", "occlusion", "overlay_text", "edit_cuts", "brightness", "setting", "idle_frames"]
def vals(k, a):
    v = T[k]["tags"][a]
    if a == "idle_frames": return ["0-2" if v <= 2 else "3-5" if v <= 5 else "6-12"]
    return v if isinstance(v, list) else [v]
def p(keys, a):
    c = collections.Counter(x for k in keys for x in vals(k, a)); n = sum(c.values()); return {x: v / n for x, v in c.items()}
def tvd(a1, a2, a):
    d1, d2 = p(a1, a), p(a2, a); return sum(abs(d1.get(x, 0) - d2.get(x, 0)) for x in set(d1) | set(d2)) / 2
rng = random.Random(762); res = {a: [] for a in AX}; mx = []
for _ in range(1000):
    s = full[:]; rng.shuffle(s); h, r = s[:71], s[71:]
    v = {a: tvd(r, h, a) for a in AX}; mx.append(max(v.values()))
    for a in AX: res[a].append(v[a])
q = lambda xs, f: round(sorted(xs)[int(f * (len(xs) - 1))], 3)
out = {a: dict(median=q(res[a], 0.5), p95=q(res[a], 0.95)) for a in AX}
out["max_over_axes"] = dict(median=q(mx, 0.5), p95=q(mx, 0.95))
R = json.load(open(sys.argv[2], encoding="utf-8")); R["perm_half_split"] = dict(n=1000, seed=762, n_full=len(full), axes=out)
json.dump(R, open(sys.argv[2], "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(json.dumps(out, ensure_ascii=False))
