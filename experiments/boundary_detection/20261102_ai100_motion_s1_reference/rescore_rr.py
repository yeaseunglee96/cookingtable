"""시험 예측은 그대로 두고 위쪽 기준만 rr(같은 설정 다시 읽기, 사전 등록상 주 값)로 바꿔 위치 비율을 다시 낸다.

재학습·재선택 없음. runs/test/models/*.txt(커밋 ffcbb33356)로 시험 20클립 강도를 다시 만들고,
먼저 b72 기준 표가 runs/test/results.json과 같은지 확인한 뒤 rr 기준 표를 만든다.
rr 판독은 f5 커밋 bdb705e43a의 runs/luna_rr_test(bench.LUNA_RUNS["rr"]가 읽음).
  python rescore_rr.py   → runs/test/results_rr.json
"""
from __future__ import annotations

import json
import subprocess

import lightgbm as lgb

import run as R

bench = R.bench


def main():
    pins = R.f5_files_pinned()
    bench.setup(R.SHARED)
    sp = bench.split()
    vids = sp["test"]
    refs = json.loads((R.F5 / "runs/ref/reference_boundaries.json").read_text(encoding="utf-8"))["clips"]
    choice = json.loads((R.HERE / "choice.json").read_text(encoding="utf-8"))
    mix = choice["mix"]
    mdir = R.HERE / "runs/test/models"
    S = {"s1_cos_w3": {v: R.pl.zn(bench.s1_cos(v, refs[v]["n"], 3)) for v in vids}}
    for motion, name in ((False, "gbm_emb"), (True, "gbm_emb_motion")):
        ms = {k: lgb.Booster(model_file=str(mdir / f"{name}_{k}.txt")) for k in R.LAYERS}
        S[f"{name}:{mix}"] = {v: R.strength(*R.predict(ms, v, refs[v]["n"], motion), mix) for v in vids}
    C = {name: R.score(s, refs, vids) for name, s in S.items()}
    rand = {v: bench.random_counts(v, refs[v]["n"], {int(d): b for d, b in refs[v]["by_d"].items()}) for v in vids}
    rows = bench.gather(vids, False)["ref"]
    have = {k: len(rows.get(f"upper_{k}", {})) for k in bench.UPPERS}
    if have["rr"] != len(vids):
        raise SystemExit(f"rr가 시험 클립 전부에 없습니다: {have}")
    old = json.loads((R.HERE / "runs/test/results.json").read_text(encoding="utf-8"))["table"]
    t_b72 = bench.summarize(C, rand, rows["upper_b72"], vids)
    same = all(t_b72[n][k]["v"] == old[n][k]["v"] for n in old if not n.startswith("_") for k in ("sparse", "dense", "all", "ratio_sparse", "ratio_dense"))
    if not same:
        raise SystemExit("다시 만든 시험 예측이 저장된 b72 결과와 다릅니다")
    t_rr = bench.summarize(C, rand, rows["upper_rr"], vids)
    f5_head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=R.F5, capture_output=True, text=True).stdout.strip()
    meta = dict(stage="test", clips=len(vids), upper_primary="rr", upper_secondary="b72", mix=mix, luna_calls=0,
                note="사전 등록상 위쪽 기준 주 값 rr이 시험 실행 시점에 없어 b72를 썼고, f5가 rr를 마친 뒤 같은 예측으로 기준값만 교체함(재학습·재선택 없음)",
                b72_reproduced=same, f5_commit_pinned=R.F5_COMMIT, f5_sha256=pins, f5_head=f5_head, upper_counts=have)
    out = R.HERE / "runs/test/results_rr.json"
    out.write_text(json.dumps(dict(meta=meta, table_rr=t_rr, table_b72=t_b72), ensure_ascii=False, indent=1), encoding="utf-8")
    for n, row in t_rr.items():
        print(n, {k: (row[k]["v"], row[k].get("ci")) for k in ("sparse", "ratio_sparse", "d4", "ratio_d4", "dense", "ratio_dense", "all") if k in row})


if __name__ == "__main__":
    main()
