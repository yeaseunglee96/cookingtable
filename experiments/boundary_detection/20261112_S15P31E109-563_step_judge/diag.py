"""사후 진단(결과를 본 뒤 만든 것, 판정·제안에 쓰지 않음): 사람끼리 전이가 보존되지 않은 이유를 나눈다. 모델 호출 없음.

분류(사람끼리 64방향의 기준 변화 A→B마다, 첫 판정 main):
- 보존: 주된 정의로 보존
- 판단불가만: 판단 불가를 같음으로 세면 보존
- 상대가_안_나눔: 상대 라벨이 τ 앞뒤 8초에 같은 이름(한 단계)을 두어 변화가 없음
- 그밖: 이름이 다름으로 판정됐거나 상대 변화가 8초 넘게 어긋남
python diag.py → diag.json
"""
import json, collections as CC, statistics as st
import judge_steps as j


def main():
    L = j.all_labels(); T = j.load_eq("main"); out = CC.Counter(); by = CC.defaultdict(CC.Counter)
    for (c, x, y), tab in T.items():
        for ref_w, pred_w in ((x, y), (y, x)):
            ref, pred = j.stages(L[c][ref_w]), j.stages(L[c][pred_w])
            ps = j.per_sec(pred)
            for e1, e2 in zip(ref, ref[1:]):
                if j.is_blank(e1[2]) or j.is_blank(e2[2]):
                    continue
                one = [e1, e2]
                strict = j.score_dir(pred, one, j.Eq(tab, pred_w == x))["trans"]
                loose = j.score_dir(pred, one, j.Eq(tab, pred_w == x, unsure_same=True))["trans"]
                tau = int(e1[1])
                bef = [ps[t] for t in range(max(int(e1[0]), tau - j.WIN), tau)]
                aft = [ps[t] for t in range(tau + 1, min(int(e2[1]), tau + j.WIN + 1, j.N))]
                mb = CC.Counter(bef).most_common(1)[0][0] if bef else None
                ma = CC.Counter(aft).most_common(1)[0][0] if aft else None
                k = "보존" if strict else ("판단불가만" if loose else ("상대가_안_나눔" if mb == ma else "그밖"))
                out[k] += 1; by[j.GROUP[c]][k] += 1
    res = dict(all=dict(out), by_group={g: dict(v) for g, v in by.items()}, total=sum(out.values()))
    (j.ME / "diag.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
