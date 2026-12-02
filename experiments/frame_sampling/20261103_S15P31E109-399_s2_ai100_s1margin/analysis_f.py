"""S15P31E109-399 F(모델 호출 0)
1. 합의 기준점(12클립): 1fps 전부 판독 두 번(dev_A, dev_C_reread)이 ±1초 안에서 둘 다 찍은 경계만 기준으로 삼아,
   각 조건이 '흔들리지 않는 경계'를 얼마나 다시 찾나.
2. 영상 종류별 집계(dev 59클립): 출처 묶음, 원본 해상도(가로), 클립 길이(120초 미만/이상)별 정답 재현율·개수 맞춤 F1.
실행: python analysis_f.py → runs/analysis_f/{consensus.csv, strata.csv}
"""
import csv
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "tools/boundary_eval"))
from boundary_eval import match_boundaries  # noqa: E402
from coverage import load_clips  # noqa: E402
from analysis_d import keep, segs_of, bounds_from_segs, tally  # noqa: E402

OUT = HERE / "runs" / "analysis_f"


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    clips = {c["key"]: c for c in load_clips() if c["split"] == "dev"}
    man = {c["clip_sha256"][:12]: c for c in json.loads((ROOT / "data/ai_training_100_20261021/manifest.json").read_text(encoding="utf-8"))["clips"]}
    sub = json.loads((HERE / "selections/subset_C.json").read_text())
    B = lambda pat, k: bounds_from_segs(segs_of(HERE / "runs" / pat.format(k=k) / "segments.json"), clips[k])

    # 1. 합의 기준점
    cons = {}
    for k in sub:
        a, b = B("dev_A/{k}/480p_b64_full", k), B("dev_C_reread/{k}/480p_b64_full", k)
        cons[k] = [p for p, _ in match_boundaries(a, b, 1)]
    conds = [("1fps 전부(1회차)", "dev_A/{k}/480p_b64_full"), ("1fps 전부(2회차)", "dev_C_reread/{k}/480p_b64_full"),
             ("120장 통째", "dev_C/{k}/480p_b120_full"), ("정답 생성 방식", "dev_C/{k}/replica_v5"),
             ("S1 27%", "dev_B/{k}/480p_b64_S1a"), ("균등 27%", "dev_B/{k}/480p_b64_C1a"), ("m2_n8 41%", "dev_B/{k}/480p_b64_C5"),
             ("S1 48%", "dev_B/{k}/480p_b64_S1b"), ("균등 48%", "dev_B/{k}/480p_b64_C1b")]
    rows = []
    for name, pat in conds:
        tp = r = 0
        for k in sub:
            pr = B(pat, k)
            tp += len(match_boundaries(pr, cons[k], 3)); r += len(cons[k])
        gt = tally([(B(pat, k), [b for b, _ in clips[k]["gt"] if keep(b, clips[k])], clips[k]["n"]) for k in sub])
        rows.append(dict(condition=name, consensus_boundaries=r, consensus_recall=round(tp / r, 3), gt_F1cm=round(gt["F1_cm"], 3)))
    with (OUT / "consensus.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    for r in rows:
        print(r)

    # 2. 영상 종류별
    def stratum(k):
        m = man[k]
        w = m.get("crop_xywh", [0, 0, 0, 0])[2]
        return dict(source=("playlist" if "playlist" in m["source_group"] else "PL·채널") if m["source_group"] else "?",
                    res="1080급" if w >= 1900 else "720급", length="120초 이상" if clips[k]["n"] >= 120 else "120초 미만")
    srow = []
    for dim in ("source", "res", "length"):
        groups = {}
        for k in clips:
            groups.setdefault(stratum(k)[dim], []).append(k)
        for g, keys in sorted(groups.items()):
            rec = {}
            for name, pat in (("C0", "dev_A/{k}/480p_b64_full"), ("S1 48%", "dev_B/{k}/480p_b64_S1b"), ("균등 48%", "dev_B/{k}/480p_b64_C1b"),
                              ("S1 27%", "dev_B/{k}/480p_b64_S1a"), ("균등 27%", "dev_B/{k}/480p_b64_C1a")):
                pairs = [(B(pat, k), [b for b, _ in clips[k]["gt"] if keep(b, clips[k])]) for k in keys]
                tp = sum(len(match_boundaries(p, g, 3)) for p, g in pairs); r = sum(len(g) for _, g in pairs)
                cm = tally([(p, g, clips[k]["n"]) for (p, g), k in zip(pairs, keys)])["F1_cm"]
                rec[f"{name}_recall"], rec[f"{name}_F1cm"] = round(tp / r, 3) if r else None, round(cm, 3)
            srow.append(dict(dimension=dim, group=g, clips=len(keys), gt=sum(len([b for b, _ in clips[k]["gt"] if keep(b, clips[k])]) for k in keys), **rec))
    with (OUT / "strata.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(srow[0])); w.writeheader(); w.writerows(srow)
    for r in srow:
        print(r)


if __name__ == "__main__":
    main()
