"""사후 탐색: 인코더 특징 이어 붙이기(enc_v1 결과를 본 뒤 정함, 개발 노출). 각 인코더를 L2 정규화 후 이어 붙이고 다시 정규화.

  python combo_enc.py --run combo_v1 && python run_enc.py evaluate --run combo_v1
"""
from __future__ import annotations

import argparse
import json

import numpy as np

import run_enc as R
from common import budget_counts, videos

COMBOS = {"ivn+pecore": ["ivn", "pecore"], "gemma+ivn": ["gemma", "ivn"], "gemma+pecore": ["gemma", "pecore"],
          "gemma+ivn+pecore": ["gemma", "ivn", "pecore"]}


def main(run):
    out = R.HERE / "runs" / run / "candidates"
    out.mkdir(parents=True, exist_ok=True)
    for key, v in sorted(videos().items()):
        counts = budget_counts(v["duration_s"])
        res = {}
        for name, encs in COMBOS.items():
            xs = [R.load(e, key) for e in encs]
            if any(x is None for x in xs):
                continue
            n = min(len(x) for x in xs)
            x = R.norm(np.hstack([R.norm(x[:n]) for x in xs]))
            for dec in ("kts", "wc3"):
                res[f"{name}__{dec}"] = R.decode(x, dec, counts)
        (out / f"{key}.json").write_text(json.dumps({"key": key, "methods": res}), encoding="utf-8")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    main(ap.parse_args().run)
