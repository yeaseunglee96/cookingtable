"""S15P31E109-369: Luna 경계를 ±W초 안에서 S1(CLIP, w=1) 변화 점수가 가장 큰 자리(초 i-0.5)로 옮긴다. 사후 시험, 모델 호출 없음.
실행: python snap.py --selection selection_robotable.json --run rt_g4x4c240b128 --level core
"""
import argparse, json, pathlib
import numpy as np
from compare import load
from ek_eval import match_boundaries, pred_from_keys
from evaluate_runs import dense, keys, merge_short
from s1_signals import MODEL, PRETRAINED, WORK, scores
HERE = pathlib.Path(__file__).resolve().parent

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--selection", required=True); ap.add_argument("--run", required=True)
    ap.add_argument("--level", default="core"); ap.add_argument("--min", type=int, default=1)
    a = ap.parse_args()
    sel = json.loads((HERE / a.selection).read_text(encoding="utf-8")); dur, ref = load(sel)
    vids = [v for v in sel["videos"] if (HERE / "runs" / a.run / v / "summary.json").exists()]
    for W in (0, 1, 2):
        tot = {t: [0, 0, 0] for t in (1.0, 2.0)}
        for v in vids:
            s = scores(np.load(WORK / "emb" / f"{MODEL}_{PRETRAINED}" / f"{v}.npy"), 1)
            rows = dense(json.loads((HERE / "runs" / a.run / v / "labels.json").read_text(encoding="utf-8")), int(dur[v]))
            pred = pred_from_keys(merge_short(keys(rows, a.level), a.min), dur[v])
            out = []
            for b in pred:
                i = int(b + 0.5); cand = [j for j in range(i - W, i + W + 1) if 1 <= j < len(s)]
                j = max(cand, key=lambda j: s[j]) if cand else i
                out.append(j - 0.5)
            out = sorted(set(out))
            for t in tot:
                m = len(match_boundaries(out, ref[v], t)); tot[t][0] += m; tot[t][1] += len(out); tot[t][2] += len(ref[v])
        print(f"W={W}: " + "  ".join(f"F1±{t:g} {2*x[0]/(x[1]+x[2]):.3f}" for t, x in tot.items()))

if __name__ == "__main__":
    main()
