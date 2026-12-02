"""판독 라벨 진단(모델 호출 없음, 개발 23편만): 라벨이 얼마나 자주 바뀌나, 어휘 크기, '없음' 비율, 정답 경계 근처 바뀜 비율.
python diag.py → runs/diag_dev.json
"""
import json, pathlib, sys
from collections import Counter

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import eval_2b  # noqa: E402,F401  (LUNA_RUNS 등록)
import lab  # noqa: E402
import evaluate_runs as ev  # noqa: E402

KINDS = ["b120f", "luna_e3", "base_e3", "lora_e3", "base_e1", "lora_e1", "q27_e3", "sonnet_app", "sonnet_single"]


def main():
    data = lab.dataset("dev")
    out = {}
    for k in KINDS:
        if k != "b120f" and not (HERE / "runs" / k).exists():
            continue
        ch = {"action": 0, "object": 0}; near = {"action": 0, "object": 0}; mins = 0.0; verbs = Counter(); objs = Counter(); none = rows_n = 0
        for v, x in data.items():
            n = int(x["duration"])
            rows = ev.dense(lab.luna_rows(v, k), n)[:n]
            mins += n / 60
            for r in rows:
                verbs[r.get("verb")] += 1; objs[r.get("object")] += 1; rows_n += 1
                none += r.get("verb") in ("none", "", None)
            for lv in ("action", "object"):
                kk = ev.keys(rows, lv)
                refs = x["refs"][lv]
                for i in range(1, len(kk)):
                    if kk[i] != kk[i - 1]:
                        ch[lv] += 1
                        near[lv] += any(abs((i - 0.5) - t) <= 2 for t in refs)
        out[k] = dict(changes_per_min={lv: round(ch[lv] / mins, 2) for lv in ch},
                      change_near_gt_share={lv: round(near[lv] / max(ch[lv], 1), 3) for lv in ch},
                      verb_vocab=len(verbs), object_vocab=len(objs), none_share=round(none / max(rows_n, 1), 3),
                      top_verbs=verbs.most_common(8))
        print(k, json.dumps(out[k], ensure_ascii=False))
    gt = {lv: round(sum(len(x["refs"][lv]) for x in data.values()) / sum(x["duration"] for x in data.values()) * 60, 2) for lv in ("action", "object")}
    out["gt_per_min"] = gt
    print("gt_per_min", gt)
    (HERE / "runs" / "diag_dev.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
