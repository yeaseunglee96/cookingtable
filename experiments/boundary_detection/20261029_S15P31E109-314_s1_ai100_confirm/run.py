"""AI100 확인 평가 실행. 분할 규칙·채점 함수는 S15P31E109-302·-301 코드를 그대로 불러 쓴다.

  python run.py candidates --run <id>   # 라벨 없이 후보 고정 → runs/<id>/candidates/<key>.json, run.json
  python run.py evaluate   --run <id>   # 마스크 적용 채점 → metrics.csv, per_clip_b4_t3.csv, deltas.csv, summary.json

모델 API 호출 없음.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import platform
import subprocess
import sys
from pathlib import Path

import numpy as np

from ai100 import CFG, HERE, ROOT, clips, masked, masks, references

ENC_DIR = ROOT / "experiments/boundary_detection/20261028_S15P31E109-302_s1_paper_encoders"
sys.path.insert(0, str(ENC_DIR))
import run_enc as R  # noqa: E402  (-302 decode·norm 과, 그 안에서 불러온 -301 채점 함수 fam)
from common import budget_counts  # noqa: E402  (-301 common: 분당 개수 → 개수)

fam = R.fam
CACHE = HERE / "cache"
TOLS = CFG["tolerances_s"]
REF = CFG["methods"]["reference"]
HYP = CFG["methods"]["hypotheses"]
METHODS = [REF, *HYP.values(), *CFG["methods"]["context"]]


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def load(enc, key, used_s):
    """앞 used_s 초의 행만. v1(앞 300초)로 뽑아 둔 특징도 같은 1초 격자라 앞부분을 잘라 쓴다."""
    p = CACHE / key / f"{enc}.npz"
    return np.load(p)["x"][:int(np.ceil(used_s - 1e-9))].astype(np.float64) if p.exists() else None


def features(name, key, used_s):
    """'gemma' 또는 'gemma+ivn+pecore' → 정규화 특징. 조합은 combo_enc 와 같이 인코더별 정규화 후 이어 붙이고 다시 정규화."""
    xs = [load(e, key, used_s) for e in name.split("+")]
    if any(x is None for x in xs):
        return None
    if len(xs) == 1:
        return R.norm(xs[0])
    n = min(len(x) for x in xs)
    return R.norm(np.hstack([R.norm(x[:n]) for x in xs]))


def cmd_candidates(run):
    out = HERE / "runs" / run
    (out / "candidates").mkdir(parents=True, exist_ok=False)
    missing = {}
    done = 0
    for key, v in sorted(clips().items()):
        counts = budget_counts(v["used_s"])
        res = {}
        for m in METHODS:
            if m == "uniform":
                res[m] = fam.uniform(v["used_s"], counts)
                continue
            enc, dec = m.split("__")
            x = features(enc, key, v["used_s"])
            if x is None:
                missing.setdefault(key, []).append(m)
                continue
            res[m] = R.decode(x, dec, counts)
        if key in missing:
            continue
        (out / "candidates" / f"{key}.json").write_text(json.dumps({"key": key, "methods": res}), encoding="utf-8")
        done += 1
    files = [HERE / f for f in ("config.yaml", "config_v2.yaml", "ai100.py", "extract_ai100.py", "run.py")] + [ENC_DIR / "run_enc.py", R.FAM / "run.py", R.FAM / "common.py"]
    (out / "run.json").write_text(json.dumps(dict(
        jira=CFG["jira"], run=run, clips_with_candidates=done, clips_missing_features=missing, methods=METHODS,
        git_head=subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip(),
        sha256={str(f.relative_to(ROOT)).replace("\\", "/"): sha(f) for f in files},
        python=platform.python_version(), numpy=np.__version__, labels_read=False, paid_model_calls=0),
        ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"candidates: {done} clips, missing {len(missing)}")


def load_candidates(run, mk, used):
    """{method: {key: {budget: [t...]}}}. 알 수 없음 구간·사용 길이 밖 후보는 뺀다(개수는 마스크 전에 정해짐)."""
    cand = {}
    for p in sorted((HERE / "runs" / run / "candidates").glob("*.json")):
        d = json.loads(p.read_text(encoding="utf-8"))
        k = d["key"]
        for m, bud in d["methods"].items():
            cand.setdefault(m, {})[k] = {b: [t for t in ts if t < used[k] and not masked(t, mk[k])] for b, ts in bud.items()}
    return cand


def cmd_evaluate(run):
    out = HERE / "runs" / run
    cv = clips()
    mk = masks()
    cand = load_candidates(run, mk, {k: v["used_s"] for k, v in cv.items()})
    keys = set.intersection(*(set(c) for c in cand.values()))
    items = [it for it in references() if it["key"] in keys]
    rng = np.random.default_rng(CFG["comparison"]["bootstrap"]["seed"])
    B = CFG["comparison"]["bootstrap"]["resamples"]
    metrics, per_clip, cache = [], [], {}
    for m, c in cand.items():
        for budget in ("2", "4", "8"):
            for tol in TOLS:
                rows = fam.counts_for(items, c, budget, tol)
                cache[(m, budget, tol)] = rows
                tp, npred, ngt = np.sum(list(rows.values()), 0)
                p, r, f = fam.prf(tp, npred, ngt)
                metrics.append(dict(method=m, budget=budget, tol=tol, clips=len(rows), tp=int(tp), pred=int(npred), gt=int(ngt),
                                    P=round(p, 4), R=round(r, 4), F1=round(f, 4),
                                    macro_F1=round(float(np.mean([fam.prf(*x)[2] for x in rows.values()])), 4)))
                if budget == "4" and tol == 3:
                    per_clip += [dict(method=m, key=k, tp=x[0], pred=x[1], gt=x[2], F1=round(fam.prf(*x)[2], 4)) for k, x in rows.items()]
    fam.write(out / "metrics.csv", metrics)
    fam.write(out / "per_clip_b4_t3.csv", per_clip)

    settings = [("F1", "4", 3)] + [(s["metric"].split()[-1], str(s["budget"]), s["tolerance"]) for s in CFG["secondary"]]
    deltas = []
    for metric, budget, tol in settings:
        base = cache[(REF, budget, tol)]
        for m in METHODS[1:]:
            pt, lo, hi, n = fam.boot_delta(items, cache[(m, budget, tol)], base, metric, rng, B)
            claim = "앞섬" if lo > 0 else ("뒤짐" if hi < 0 else "차이 확인 안 됨")
            role = next((h for h, x in HYP.items() if x == m), "context")
            deltas.append(dict(method=m, role=role, metric=metric, budget=budget, tol=tol, clips=n,
                               delta=round(pt, 4), lo=round(lo, 4), hi=round(hi, 4), claim=claim))
    fam.write(out / "deltas.csv", deltas)

    prim = {d["method"]: d for d in deltas if (d["metric"], d["budget"], d["tol"]) == ("F1", "4", 3)}
    summary = dict(
        jira=CFG["jira"], run=run, clips=len(items), originals=len({it["cluster"] for it in items}),
        gt_scored=int(sum(len(it["boundaries"]) for it in items)), gt_all=int(sum(it["all_boundaries"] for it in items)),
        minutes_used=round(sum(cv[it["key"]]["used_s"] for it in items) / 60, 1),
        label_sha256={it["key"]: it["label_sha256"] for it in items},
        reference_F1=next(x["F1"] for x in metrics if (x["method"], x["budget"], x["tol"]) == (REF, "4", 3)),
        primary={h: prim[m] for h, m in HYP.items()}, reference_status=CFG["data"]["reference_status"])
    (out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k != "label_sha256"}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["candidates", "evaluate"])
    ap.add_argument("--run", required=True)
    a = ap.parse_args()
    (cmd_candidates if a.cmd == "candidates" else cmd_evaluate)(a.run)
