"""S15P31E109-345: 같은 방식 판독 실행끼리 초 단위 동사가 어디서 엇갈리는지 센다(동사 목록 v5 설계 근거). 모델 호출 없음.

- 동사 쌍(순서 무시)별 엇갈린 초 수와 전체 엇갈림 중 비율, 그 엇갈림이 동사 묶음(family)도 바꾸는지.
- 쇼츠 경계(동사 묶음, 최소 3초) 중 한 실행에만 있는 경계 ±2초 안에서 엇갈린 동사 쌍(쇼츠 흔들림에 직접 영향을 준 쌍).
실행: python verb_confusion.py --runs v4lb18-a v4lb18-b v4lb18-c v4lb18-d [--selection selection.json]
"""
import argparse
import collections
import itertools
import json

from evaluate import HERE
from evaluate_v4 import FAMILY
import s4_rules


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", nargs="+", required=True)
    ap.add_argument("--selection", default="selection.json")
    ap.add_argument("--top", type=int, default=15)
    a = ap.parse_args()
    clips = [c["clip_sha256"][:12] for c in json.loads((HERE / a.selection).read_text(encoding="utf-8"))]
    pair, near, total, dis, cross = collections.Counter(), collections.Counter(), 0, 0, 0
    for ra, rb in itertools.combinations(a.runs, 2):
        for k in clips:
            A = json.loads((HERE / "runs" / ra / k / "labels.json").read_text(encoding="utf-8"))
            B = json.loads((HERE / "runs" / rb / k / "labels.json").read_text(encoding="utf-8"))
            n = min(len(A), len(B))
            ea = {s[0] for s in s4_rules.segments(s4_rules.keyseq(A[:n], "family"), 3)[1:]}
            eb = {s[0] for s in s4_rules.segments(s4_rules.keyseq(B[:n], "family"), 3)[1:]}
            lone = [e for e in ea if all(abs(e - f) > 2 for f in eb)] + [e for e in eb if all(abs(e - f) > 2 for f in ea)]
            for t in range(n):
                va, vb = A[t].get("verb"), B[t].get("verb")
                total += 1
                if va == vb:
                    continue
                dis += 1
                key = tuple(sorted([str(va), str(vb)]))
                pair[key] += 1
                cross += FAMILY.get(va) != FAMILY.get(vb)
                if any(abs(t - e) <= 2 for e in lone):
                    near[key] += 1
    print(f"초 {total}, 동사 엇갈림 {dis} ({dis / total:.1%}), 그중 동사 묶음도 다름 {cross} ({cross / dis:.1%})")
    print("동사 쌍별 엇갈림(전체 엇갈림 중 비율, 묶음 변화 여부)")
    for (x, y), c in pair.most_common(a.top):
        print(f"  {x:>11s} ~ {y:<11s} {c:5d} {c / dis:6.1%}  {'묶음 다름' if FAMILY.get(x) != FAMILY.get(y) else ''}")
    nt = sum(near.values())
    print(f"쇼츠 경계가 한쪽에만 생긴 곳 ±2초의 엇갈림 {nt}")
    for (x, y), c in near.most_common(a.top):
        print(f"  {x:>11s} ~ {y:<11s} {c:5d} {c / nt:6.1%}")
    out = {"total": total, "disagree": dis, "cross_family": cross,
           "pairs": [[x, y, c] for (x, y), c in pair.most_common()], "near_lone_edges": [[x, y, c] for (x, y), c in near.most_common()]}
    (HERE / "runs" / f"verb_confusion_{'_'.join(a.runs) if len(a.runs) <= 2 else a.runs[0] + '_x' + str(len(a.runs))}.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
