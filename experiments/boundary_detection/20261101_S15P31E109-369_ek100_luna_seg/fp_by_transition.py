"""S15P31E109-369: 회사 정답에 없는 예측 경계(오탐)를 판독 동사 전환(앞→뒤)별로 센다. 모델 호출 없음.
실행: python fp_by_transition.py --run rt_g3x3c320b36
"""
import argparse, collections, json, pathlib
from ek_eval import match_boundaries, pred_from_keys
from evaluate_runs import dense, keys, FAMILY
from robotable_gt import boundaries
HERE = pathlib.Path(__file__).resolve().parent

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--run", required=True); ap.add_argument("--tol", type=float, default=2.0)
    a = ap.parse_args()
    sel = json.loads((HERE / "selection_robotable.json").read_text(encoding="utf-8"))
    fp, tp = collections.Counter(), collections.Counter()
    for v in sel["videos"]:
        m = sel["meta"][v]; ref, _ = boundaries(m["sheet"], m["duration_s"])
        p = HERE / "runs" / a.run / v / "labels.json"
        if not p.exists(): continue
        r = dense(json.loads(p.read_text(encoding="utf-8")), int(m["duration_s"]))
        k = keys(r, "action"); pred = pred_from_keys(k, m["duration_s"])
        ok = {pp for pp, _ in match_boundaries(pred, ref, a.tol)}
        for b in pred:
            i = int(b + 0.5); tr = f"{FAMILY.get(r[i-1]['verb'],'?')}>{FAMILY.get(r[i]['verb'],'?')}"
            (tp if b in ok else fp)[tr] += 1
    print("전환            오탐  정탐  정밀도")
    for tr, n in (fp + tp).most_common(25):
        print(f"{tr:16s}{fp[tr]:5d}{tp[tr]:6d}  {tp[tr]/n:.2f}")

if __name__ == "__main__":
    main()
