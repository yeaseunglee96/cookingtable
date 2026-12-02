"""탐색(사후) 조합: Gemma · KTS 후보 일부를 사건 특화 방법의 상위 후보로 바꾸기.

families_v1 의 사건 유형 표(A·B)를 본 뒤 정한 규칙이므로 개발 노출 결과다. 독립 검증으로 쓰지 않는다.
  python combos.py --run combos_v1
규칙: 총 예산 T/분 중 전문 방법마다 1/분을 배정하고 나머지는 Gemma · KTS(같은 KTS를 더 작은 k로 다시 풂).
전문 방법 후보는 순위대로 보며, 이미 고른 후보와 3초 안이면 건너뛴다. 라벨을 읽지 않는다.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from common import S1B, kts_boundaries, videos  # noqa: E402
from methods import GAP, N06_score_ranked, N09_score_ranked, Feats  # noqa: E402

GEMMA = S1B / "runs/20261019_unified/features"
SPECIAL = {"obj": N06_score_ranked, "rot": N09_score_ranked}
COMBOS = {  # 이름: (총 분당 예산, 전문 방법 목록)
    "C1_gemma3_obj1": (4, ["obj"]), "C2_gemma3_rot1": (4, ["rot"]), "C3_gemma2_obj1_rot1": (4, ["obj", "rot"]),
    "C4_gemma7_obj1": (8, ["obj"]), "C5_gemma7_rot1": (8, ["rot"]), "C6_gemma6_obj1_rot1": (8, ["obj", "rot"]),
    "R4_gemma4_check": (4, []), "R8_gemma8_check": (8, []),
}


def main(run):
    out = HERE / "runs" / run / "candidates"
    out.mkdir(parents=True, exist_ok=True)
    for key, v in sorted(videos().items()):
        g = GEMMA / f"sha256-{key}.egemma2_280tok_full_1fps_fp32.npz"
        if not g.exists():
            continue
        feats = np.load(g)["frames"].astype(np.float64)
        F = Feats(key)
        ranked = {name: fn(F) for name, fn in SPECIAL.items()}
        res = {}
        for cname, (total, spec) in COMBOS.items():
            k_total = round(total * v["duration_s"] / 60)
            k_spec = round(1 * v["duration_s"] / 60)
            k_g = max(0, k_total - k_spec * len(spec))
            sel = list(kts_boundaries(feats, k_g, 3))
            for s in spec:
                added = 0
                for t in ranked[s]:
                    if added >= k_spec:
                        break
                    if all(abs(t - u) >= GAP for u in sel):
                        sel.append(t)
                        added += 1
            res[cname] = {str(total): sorted(round(float(t), 3) for t in sel)}
        (out / f"{key}.json").write_text(json.dumps({"key": key, "duration_s": v["duration_s"], "methods": res}), encoding="utf-8")
        print(key, "ok", flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    main(ap.parse_args().run)
