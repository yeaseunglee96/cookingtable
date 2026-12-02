"""S15P31E109-369: S1(CLIP 변화 점수)로 Luna가 볼 초를 고른다. 모델 API 호출 없음.

keep = {k초마다 한 장} ∪ {변화 점수 상위(분당 d개) 후보 경계 b = i-0.5의 양옆 초 i-1, i}.
정답을 보지 않는다. 출력: keep_k{k}_d{d}_<selection>.json = {video: [초,...]}
실행: <venv>/python make_keep.py --selection selection_dev.json --k 5 --d 12
"""
import argparse
import json
import pathlib

import numpy as np

from s1_signals import HERE, MODEL, PRETRAINED, WORK, pick, scores


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--selection", required=True)
    ap.add_argument("--k", type=int, required=True)
    ap.add_argument("--d", type=int, required=True)
    ap.add_argument("--w", type=int, default=1)
    a = ap.parse_args()
    videos = json.loads((HERE / a.selection).read_text(encoding="utf-8"))["videos"]
    out, stats = {}, []
    for v in videos:
        e = np.load(WORK / "emb" / f"{MODEL}_{PRETRAINED}" / f"{v}.npy")
        n = len(e)
        cand = pick(scores(e, a.w), round(a.d * n / 60))
        keep = set(range(0, n, a.k))
        for b in cand:
            keep |= {int(b - 0.5), int(b + 0.5)}
        out[v] = sorted(t for t in keep if 0 <= t < n)
        stats.append(len(out[v]) / n)
    name = f"keep_k{a.k}_d{a.d}_{pathlib.Path(a.selection).stem}.json"
    (HERE / name).write_text(json.dumps(out))
    print(name, "판독 비율", round(sum(stats) / len(stats), 3))


if __name__ == "__main__":
    main()
