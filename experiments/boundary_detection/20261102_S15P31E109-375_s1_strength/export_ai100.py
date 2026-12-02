"""S15P31E109-375: AI100 129클립에 최종 결합(S1 + Luna 120장 v4f 라벨, run_iter.lfuse)을 적용해 앱용 강도·굵기별 경계를 내보낸다.
새 판독 호출 없음(370 라벨 재사용). AI100은 사람 정답이 없어 정확도 주장 없음.
출력: runs/ai100_strength/<clip>.json = {duration, strength[초], boundaries{d: [초...]}}, summary.json
"""
import json
import time

import numpy as np

import demo_ai100 as demo  # LUNA_RUNS에 370 경로를 더한다
import lab
import run_iter as ri

DENS = (1, 2, 4, 6, 8, 12)


def main():
    clips = json.loads((demo.A370 / "selection_ai100.json").read_text(encoding="utf-8"))["videos"]
    t0 = time.time()
    demo.ensure_emb(clips)
    t_emb = time.time() - t0
    out_dir = lab.HERE / "runs" / "ai100_strength"
    out_dir.mkdir(parents=True, exist_ok=True)
    tot_s, t1 = 0, time.time()
    for v in clips:
        s = ri.lfuse(v, ("b120f",))
        n = len(s)
        tot_s += n
        b = {d: lab.pick(s, max(1, round(d * n / 60)), dur=n) for d in DENS}
        (out_dir / f"{v}.json").write_text(json.dumps({"clip": v, "duration_s": n, "method": "lfuse b120f (S1 CLIP B/16 w3 + Luna 120장 v4f 라벨 바뀜 + 라벨 글 의미 거리)",
                                                       "strength": [round(float(x), 3) for x in s], "boundaries_by_per_min": b}), encoding="utf-8")
    summ = dict(clips=len(clips), video_minutes=round(tot_s / 60, 1), embed_s=round(t_emb, 1), fuse_s=round(time.time() - t1, 1), new_model_calls=0)
    (out_dir / "summary.json").write_text(json.dumps(summ, indent=1), encoding="utf-8")
    print(summ)


if __name__ == "__main__":
    main()
