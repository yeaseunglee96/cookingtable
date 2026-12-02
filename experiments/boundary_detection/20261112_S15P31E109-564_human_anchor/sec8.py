"""q1_profile.py 의 1~27행(판독 불러오기)과 8절만 그대로 실행한다. 다른 절은 박재현 라벨·공개 주석이 필요해 뺐다."""
import sys, os, json
D = sys.argv[1]; sys.path.insert(0, D); os.chdir(D)
src = open(os.path.join(D, "q1_profile.py"), encoding="utf-8").read().splitlines()
head = "\n".join(src[:27]); s8 = [i for i, l in enumerate(src) if "# 8. 이름 일치" in l][0]
end = s8 + 1
while end < len(src) and "# 9. 재료" not in src[end]:
    end += 1
g = {"__file__": os.path.join(D, "q1_profile.py"), "__name__": "x"}
exec(head + "\n" + "\n".join(src[s8:end]), g)
# 영상별 재료 값과 사람 라벨 초 가운데 MAP 없음(None)으로 빠진 초
R, HYO, humans, map_hit = g["R"], g["HYO"], g["humans"], g["map_hit"]
out = {}
for nm in R:
    per = {}; skip = 0
    for c in HYO:
        n = ok = vk = 0
        for a, b, l in humans(c)["장효준"]:
            for t in range(int(a), min(int(b), 180)):
                h = map_hit(R[nm][c][t], l)
                if h is None: skip += 1; continue
                n += 1; vk += h[0]; ok += h[1]
        per[c] = dict(n=n, verb=vk, obj=ok)
    out[nm] = dict(per_clip=per, unmapped_sec=skip)
json.dump(out, open(sys.argv[2], "w", encoding="utf-8"), ensure_ascii=False, indent=1)
