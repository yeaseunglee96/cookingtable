"""S15P31E109-399 G: -400 EmbeddingGemma-2 임베딩으로 AI100 클립 전체 길이의 S1(Gemma·KTS) 후보를 만든다(모델 호출 0).

-314와 같은 함수: 특징 L2 정규화(-302 run_enc.norm) → -301 common.kts_boundaries(x, k, 3), k = budget_counts(길이)(분당 2·4·8개).
재현 확인: 앞 120초만 잘라 만든 후보가 -314 runs/ai100_v2/candidates의 gemma__kts와 같은지 비교한다.
임베딩: 브랜치 data/S15P31E109-400-ai100-egemma의 emb/ai100-<clip12>.npy(초 수 × 768). 이 저장소 작업 트리에 없으면 --emb로 폴더를 준다.
실행(ek100 venv, numpy 필요): python s1_full.py --emb <emb 폴더>  →  runs/s1_full/candidates/<clip12>.json, runs/s1_full/check_120.json
"""
import argparse
import json
import pathlib
import sys

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "experiments/boundary_detection/20261028_S15P31E109-301_s1_method_families"))
from common import budget_counts, kts_boundaries  # noqa: E402

CAND314 = ROOT / "experiments/boundary_detection/20261029_S15P31E109-314_s1_ai100_confirm/runs/ai100_v2/candidates"


def norm(x):  # -302 run_enc.norm
    return x / np.maximum(np.linalg.norm(x, axis=1, keepdims=True), 1e-12)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--emb", required=True)
    a = ap.parse_args()
    emb = pathlib.Path(a.emb)
    out = HERE / "runs" / "s1_full"
    (out / "candidates").mkdir(parents=True, exist_ok=True)
    man = {c["clip_sha256"][:12]: c for c in json.loads((ROOT / "data/ai_training_100_20261021/manifest.json").read_text(encoding="utf-8"))["clips"]}
    check, done = [], 0
    for key, c in sorted(man.items()):
        p = emb / f"ai100-{key}.npy"
        if not p.exists():
            continue
        x = norm(np.load(p).astype(np.float64))
        n = len(x)
        res = {r: kts_boundaries(x, k, 3) for r, k in budget_counts(n).items()}
        (out / "candidates" / f"{key}.json").write_text(json.dumps({"key": key, "seconds": n, "duration_s": c["duration_s"],
                                                                    "gemma__kts": res}), encoding="utf-8")
        done += 1
        old = CAND314 / f"{key}.json"
        if old.exists():
            m = min(n, 120)
            mine = {r: kts_boundaries(x[:m], k, 3) for r, k in budget_counts(m).items()}
            ref = json.loads(old.read_text(encoding="utf-8"))["methods"]["gemma__kts"]
            check.append(dict(clip=key, same={r: [round(t, 3) for t in mine[r]] == [round(t, 3) for t in ref[r]] for r in ref}))
    same = sum(all(c["same"].values()) for c in check)
    (out / "check_120.json").write_text(json.dumps(dict(clips=len(check), identical=same, detail=check), ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"candidates {done} clips; 앞 120초 재현 {same}/{len(check)}")


if __name__ == "__main__":
    main()
