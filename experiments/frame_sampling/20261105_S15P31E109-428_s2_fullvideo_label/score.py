"""S15P31E109-428: 판독 라벨을 정답 labels.ai.csv와 초 단위로 비교한다(모델 호출 0).

- 읽지 않은 초: 앞 판독 라벨을 이어 쓴다(첫 판독 앞은 첫 라벨). 모든 조건에 같은 규칙. 클립의 모든 초를 채점한다.
- 주 지표 emb_label: 초마다 정답 라벨과 판독 라벨을 all-MiniLM-L6-v2 문장 임베딩으로 바꾼 코사인 유사도의 평균(-399와 같은 모델·함수).
  바닥 emb_label_shuf: 같은 클립 안에서 판독 라벨의 시간을 섞은 값.
- 보조: MoF(글자 일치), Edit, 구간 F1@25(라벨 일치), description 유사도, 앞 120초·120초 이후 나눔, 토큰·호출.
함수는 -399 score.py에서 가져온다. 실행: python score.py runs/<run> → <run>/scores.csv
"""
import csv
import importlib.util
import json
import pathlib
import random
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]
D399 = ROOT / "experiments/frame_sampling/20261103_S15P31E109-399_s2_ai100_s1margin"
sys.path.insert(0, str(D399))
sys.path.insert(0, str(HERE))
import coverage as C428  # noqa: E402  (이 폴더 coverage.py)

load = C428.load
_spec = importlib.util.spec_from_file_location("score399", D399 / "score.py")
S = importlib.util.module_from_spec(_spec)
sys.modules["coverage"] = C428._c399  # -399 score.py는 -399 coverage를 불러온다
_spec.loader.exec_module(S)
sys.modules["coverage"] = C428


def filled(segs, n):
    lab = S.per_second(segs, n)
    desc = S.per_second(segs, n, "description")
    first = next((i for i, x in enumerate(lab) if x), None)
    if first is None:
        return lab, desc
    for t in range(n):
        if not lab[t]:
            src = t - 1 if t > first else first
            lab[t], desc[t] = lab[src], desc[src]
    return lab, desc


def main():
    run = pathlib.Path(sys.argv[1]).resolve()
    emb = S.embedder()
    clips = {c["key"]: c for c in load(gt_test=True)}
    rows = []
    for rec_path in sorted(run.glob("*/*/receipt.json")):
        rec = json.loads(rec_path.read_text(encoding="utf-8"))
        c = clips[rec["clip"]]
        n = c["n"]
        segs = sorted(json.loads((rec_path.parent / "segments.json").read_text(encoding="utf-8")), key=lambda s: float(s["start_s"]))
        pl, pd = filled(segs, n)
        gl = S.per_second([dict(start_s=s, end_s=e, label=l) for s, e, l in c["segs_l"]], n)
        gd = S.per_second(S.GT_DESC[rec["clip"]], n, "description")
        row = dict(clip=rec["clip"], cond=rec["selection"], seconds=n, frames=rec["frames"], frames_pct=round(100 * rec["frames"] / n, 1),
                   calls=rec["calls"], ok_calls=rec["ok_calls"], input_tokens=rec["input_tokens"], output_tokens=rec["output_tokens"],
                   elapsed_s=rec["elapsed_s"])
        for part, lo, hi in (("", 0, n), ("_front", 0, min(n, 120)), ("_after", 120, n)):
            ts = [t for t in range(lo, hi) if gl[t]]
            if not ts:
                continue
            gv, pv = emb([gl[t] for t in ts]), emb([pl[t] or "-" for t in ts])
            row[f"emb_label{part}"] = round(sum(S.cos(a, b) for a, b in zip(gv, pv)) / len(ts), 4)
            row[f"secs{part}"] = len(ts)
            if part == "":
                perm = random.Random(f"{rec['clip']}|shuffle").sample(range(len(ts)), len(ts))
                row["emb_label_shuf"] = round(sum(S.cos(gv[i], pv[j]) for i, j in enumerate(perm)) / len(ts), 4)
                row["MoF_exact"] = round(sum(S.norm(pl[t]) == S.norm(gl[t]) for t in ts) / len(ts), 4)
                gdv, pdv = emb([gd[t] or "-" for t in ts]), emb([pd[t] or "-" for t in ts])
                row["emb_desc"] = round(sum(S.cos(a, b) for a, b in zip(gdv, pdv)) / len(ts), 4)
        pr, gr = S.runs_of([S.norm(x) for x in pl]), S.runs_of([S.norm(x) for x in gl])
        row["Edit"] = round(S.edit_score(pr, gr), 2)
        row["segF1@25_label"] = round(S.seg_f1(pr, gr, 0.25, True), 4)
        row["pred_segments"], row["gt_segments"] = len(pr), len(gr)
        rows.append(row)
    keys = list(dict.fromkeys(k for r in rows for k in r))
    with (run / "scores.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=keys); w.writeheader(); w.writerows(rows)
    print(f"{len(rows)} rows -> {run / 'scores.csv'}")


if __name__ == "__main__":
    main()
