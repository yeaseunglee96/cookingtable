"""S15P31E109-428: AI100 129클립 전체 길이 S1(Gemma·KTS) 후보를 만든다(모델 호출 0).

-399 s1_full.py와 같은 함수·설정이다(특징 L2 정규화 → -301 common.kts_boundaries(x, k, 3), 분당 2·4·8개).
-399는 -400 임베딩이 108클립만 있을 때 돌려서, 129클립이 모인 뒤 여기서 다시 만든다.
실행(numpy 필요): python s1_full.py --emb <-400 emb 폴더>  →  runs/s1_full/candidates/<clip12>.json, runs/s1_full/check_399.json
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

OLD = ROOT / "experiments/frame_sampling/20261103_S15P31E109-399_s2_ai100_s1margin/runs/s1_full/candidates"


def norm(x):  # -302 run_enc.norm
    return x / np.maximum(np.linalg.norm(x, axis=1, keepdims=True), 1e-12)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--emb", required=True)
    emb = pathlib.Path(ap.parse_args().emb)
    out = HERE / "runs" / "s1_full"
    (out / "candidates").mkdir(parents=True, exist_ok=True)
    man = {c["clip_sha256"][:12]: c for c in json.loads((ROOT / "data/ai_training_100_20261021/manifest.json").read_text(encoding="utf-8"))["clips"]}
    missing, same, compared = [], 0, 0
    for key, c in sorted(man.items()):
        p = emb / f"ai100-{key}.npy"
        if not p.exists():
            missing.append(key)
            continue
        x = norm(np.load(p).astype(np.float64))
        res = {r: kts_boundaries(x, k, 3) for r, k in budget_counts(len(x)).items()}
        rec = {"key": key, "seconds": len(x), "duration_s": c["duration_s"], "gemma__kts": res}
        (out / "candidates" / f"{key}.json").write_text(json.dumps(rec), encoding="utf-8")
        if (OLD / f"{key}.json").exists():  # -399 108클립과 같은 값이 나오는지
            compared += 1
            same += json.loads((OLD / f"{key}.json").read_text(encoding="utf-8"))["gemma__kts"] == json.loads(json.dumps(res))
    chk = dict(clips=len(man) - len(missing), missing=missing, compared_with_399=compared, identical_to_399=same)
    (out / "check_399.json").write_text(json.dumps(chk, ensure_ascii=False, indent=1), encoding="utf-8")
    print(chk)


if __name__ == "__main__":
    main()
