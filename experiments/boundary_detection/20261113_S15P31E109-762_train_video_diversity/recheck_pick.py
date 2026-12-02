"""마디 6-1: 재실행 일치 확인용 30클립을 고정 규칙으로 고른다(모델 호출 없음).
분류 대상 클립을 묶음별로 나누고, 묶음 크기 비율대로 30개를 배분(큰 나머지 순, 묶음마다 최소 1)한 뒤 묶음 안에서 클립 ID 순 앞에서부터 고른다.
python recheck_pick.py <clips.json> <출력 json>
"""
import json, sys, collections
cl = [c for c in json.load(open(sys.argv[1], encoding="utf-8"))["clips"] if c["status"] == "분류 대상"]
by = collections.defaultdict(list)
for c in cl: by[c["bundle"]].append(c["clip"])
N = 30; tot = len(cl)
q = {b: max(1, int(N * len(v) / tot)) for b, v in by.items()}
rem = sorted(by, key=lambda b: -(N * len(by[b]) / tot - int(N * len(by[b]) / tot)))
i = 0
while sum(q.values()) < N: q[rem[i % len(rem)]] += 1; i += 1
while sum(q.values()) > N: b = max(q, key=q.get); q[b] -= 1
pick = sorted(x for b in by for x in sorted(by[b])[:q[b]])
json.dump(dict(rule=__doc__.splitlines()[1], per_bundle=q, clips=pick), open(sys.argv[2], "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(q, len(pick))
