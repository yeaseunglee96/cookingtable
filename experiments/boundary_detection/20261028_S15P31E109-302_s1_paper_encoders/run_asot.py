"""ASOT 분할기 후보 생성(config_asot.yaml 사전 고정). 채점은 run_enc.py evaluate를 그대로 쓴다.

  python run_asot.py --run asot_v1             # 라벨 미사용 → runs/<run>/candidates/<key>.json, run.json
  python run_enc.py evaluate --run asot_v1     # metrics.csv, deltas.csv, events.csv
"""
from __future__ import annotations

import argparse
import hashlib
import json
import time
from collections import defaultdict

from asot_own import asot, change_score, prototypes
from run_enc import ENCODERS, HERE, SEED, budget_counts, load, norm, ranked, videos

VARIANTS = {"asotk8": (8, 0.0), "asotk16": (16, 0.0), "asotk8p15": (8, 0.15)}


def main(run):
    out = HERE / "runs" / run
    (out / "candidates").mkdir(parents=True, exist_ok=True)
    timing = defaultdict(float)
    for key, v in sorted(videos().items()):
        counts = budget_counts(v["duration_s"])
        res = {}
        for enc in ENCODERS:
            x = load(enc, key)
            if x is None:
                continue
            x = norm(x)
            for name, (k, rho) in VARIANTS.items():
                t0 = time.perf_counter()
                r = ranked(change_score(asot(prototypes(x, k, rho, SEED))))
                res[f"{enc}__{name}"] = {b: sorted(round(t, 3) for t in r[:n]) for b, n in counts.items()}
                timing[f"{enc}__{name}"] += time.perf_counter() - t0
        (out / "candidates" / f"{key}.json").write_text(json.dumps({"key": key, "duration_s": v["duration_s"], "methods": res}), encoding="utf-8")
        print(key, len(res), flush=True)
    (out / "run.json").write_text(json.dumps({
        "run": run, "created": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "config_sha256": {f: hashlib.sha256((HERE / f).read_bytes()).hexdigest() for f in ("config.yaml", "config_asot.yaml")},
        "code_sha256": {f: hashlib.sha256((HERE / f).read_bytes()).hexdigest() for f in ("run_asot.py", "asot_own.py", "run_enc.py")},
        "decode_seconds_total": {k: round(t, 2) for k, t in timing.items()},
        "labels_read": False, "model_api_calls": 0, "external_code_run": False}, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    main(ap.parse_args().run)
