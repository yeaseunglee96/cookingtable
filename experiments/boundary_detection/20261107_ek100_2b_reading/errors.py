"""개발 23편 오류 분석(호출 없음): 같은 3초 장면에서 2B LoRA와 Luna의 대상·동사가 얼마나 같은가, 자주 엇갈리는 짝.
python errors.py → runs/errors_dev.json"""
import json, pathlib, sys
from collections import Counter
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import eval_2b  # noqa: E402,F401
import lab  # noqa: E402
out = {}
for k in ("lora_e3", "base_e3", "q27_e3"):
    if not (HERE / "runs" / k).exists():
        continue
    same_o = same_v = n = 0; conf = Counter(); vconf = Counter(); per = {}
    for v in lab.dataset("dev"):
        L = {int(r["t"]): r for r in lab.luna_rows(v, "luna_e3")}
        M = {int(r["t"]): r for r in lab.luna_rows(v, k)}
        a = b = 0
        for t in L.keys() & M.keys():
            lo, mo = (L[t].get("object") or ""), (M[t].get("object") or "")
            lv, mv = L[t].get("verb"), M[t].get("verb")
            n += 1; a += 1; same_o += lo == mo; b += lo == mo; same_v += lv == mv
            if lo != mo: conf[(lo, mo)] += 1
            if lv != mv: vconf[(lv, mv)] += 1
        per[v] = round(b / max(a, 1), 3)
    out[k] = dict(object_agree=round(same_o / n, 3), verb_agree=round(same_v / n, 3), frames=n,
                  top_object_pairs_luna_vs_model=[[f"{x}→{y}", c] for (x, y), c in conf.most_common(12)],
                  top_verb_pairs=[[f"{x}→{y}", c] for (x, y), c in vconf.most_common(10)], per_video_object_agree=per)
    print(k, out[k]["object_agree"], out[k]["verb_agree"], out[k]["top_object_pairs_luna_vs_model"][:8], out[k]["top_verb_pairs"][:6])
(HERE / "runs" / "errors_dev.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
