"""Verify cross-run candidates and metrics without importing experiment code."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import time

import numpy as np
from verify_frozen_baselines import ROOT, solve

HERE = Path(__file__).resolve().parent.parent


def load(p):
    return json.loads(p.read_text(encoding="utf-8"))


def read_csv(p):
    with p.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def independent_orders(scores):
    n = len(scores)
    positions = list(range(1, n-1))
    peaks = [i for i in positions if scores[i] >= scores[i-1] and scores[i] > scores[i+1]]
    key = lambda i: (-float(scores[i]), i)
    sequence = sorted(peaks, key=key) + sorted(positions, key=key)
    centers, used = [], set()
    for i in sequence:
        if i not in used:
            centers.append(i)
            used.add(i)
    native, used = [], set()
    for i in sequence:
        for j in (i-1, i+1):
            if j not in used:
                native.append(j)
                used.add(j)
    native.extend(j for j in range(n) if j not in used)
    assert len(native) == len(set(native)) == n
    return {"native_observation_times": native, "center_adapter": centers}


def main(run, output):
    started = time.perf_counter()
    out = Path(output)
    if out.exists():
        raise RuntimeError("Refuse to overwrite validation evidence")
    directory = HERE / "runs" / run
    snap = HERE / "source_snapshot" / run
    receipt = load(directory / "execution_receipt.json")
    for name, digest in receipt["outputs"].items():
        assert hashlib.sha256((directory/name).read_bytes()).hexdigest() == digest
    protocol = load(snap/"contract.json")
    cohort = load(snap/"cohort.json")["videos"]
    byid = {v["video_id"]: v for v in cohort}
    candidates = load(directory/"candidates.json")
    times = np.load(snap/"times.npz", allow_pickle=False)
    selector_checks = []
    for model in protocol["score_sources"]:
        with np.load(snap/(model["name"]+"_oof_scores.npz"), allow_pickle=False) as scores:
            for v in cohort:
                orders = independent_orders(scores[v["id"]])
                ts = times[v["id"]]
                for adapter, order in orders.items():
                    name = model["name"]+"__"+adapter
                    valid = [i for i in order if 0 < ts[i] < v["duration_s"]]
                    for rate in protocol["rates_per_minute"]:
                        k = round(rate*v["duration_s"]/60)
                        expected = sorted(float(ts[i]) for i in valid[:k])
                        assert candidates[name][v["id"]][str(rate)] == expected, (name, v["id"], rate)
                        selector_checks.append((name,v["id"],rate))
    detail = read_csv(directory/"per_video.csv")
    batches = {}
    max_mae_difference = 0.
    for row in detail:
        v = byid[row["video_id"]]
        pred = candidates[row["method"]][v["id"]][str(int(row["budget_per_min"]))]
        assert pred == sorted(set(pred))
        assert int(row["target_candidates"]) == round(int(row["budget_per_min"])*v["duration_s"]/60)
        tp, err = solve(v["boundaries"], pred, float(row["tolerance_s"]))
        labels, count = len(v["boundaries"]), len(pred)
        assert (int(row["found"]),int(row["labels"]),int(row["candidates"])) == (tp,labels,count)
        assert abs(float(row["f1"])-2*tp/(labels+count)) < 1e-12
        assert abs(float(row["precision"])-(tp/count if count else 0)) < 1e-12
        assert abs(float(row["recall"])-(tp/labels if labels else 0)) < 1e-12
        if tp:
            d=abs(float(row["matched_mae_s"])-err/tp)
            max_mae_difference=max(max_mae_difference,d)
            assert d < 1e-9, (row,d)
        key=(row["method"],int(row["budget_per_min"]),float(row["tolerance_s"]))
        batches.setdefault(key,[]).append((tp,labels,count,err,2*tp/(labels+count)))
    summary = read_csv(directory/"summary.csv")
    for row in summary:
        key=(row["method"],int(row["budget_per_min"]),float(row["tolerance_s"]))
        rows=batches[key]
        assert len(rows)==32
        tp,labels,count,err=(sum(r[i] for r in rows) for i in range(4))
        assert (int(row["found"]),int(row["labels"]),int(row["candidates"]))==(tp,labels,count)
        assert abs(float(row["f1"])-2*tp/(labels+count))<1e-12
        assert abs(float(row["macro_f1"])-float(np.mean([r[4] for r in rows])))<1e-12
        if tp:
            # Runner aggregates pair errors rounded to 4 decimals by published matcher.
            d=abs(float(row["matched_mae_s"])-err/tp)
            max_mae_difference=max(max_mae_difference,d)
            assert d <= 0.000051
    report=dict(status="passed",run=run,methods=len(candidates),video_conditions=len(detail),
                summary_conditions=len(summary),selector_conditions=len(selector_checks),
                solver="independent Hungarian + greedy; independently rebuilt selectors",
                maximum_mae_difference_s=max_mae_difference,
                scope="Exact selector predictions, maximum matching counts, per-video/pooled metrics and receipt output hashes",
                model_inference=False,code_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                seconds=time.perf_counter()-started)
    out.write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(report,ensure_ascii=False))


if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--run",required=True);p.add_argument("--output",required=True)
    a=p.parse_args();main(a.run,a.output)
