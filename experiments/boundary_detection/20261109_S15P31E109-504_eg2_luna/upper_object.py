"""대상 이름 상한(모델 호출 없음, 개발 23편만). Luna가 대상이 바뀐다고 본 시점은 그대로 두고, 각 구간의 대상 이름만 EK100 사람 정답 명사로 바꿔 채점한다.
python upper_object.py → runs/upper/gtobj/<영상>/labels.json, runs/upper_object.json
"""
import collections, json, pathlib, sys

HERE = pathlib.Path(__file__).resolve().parent
B = HERE.parent
sys.path.insert(0, str(B / "20261102_S15P31E109-375_s1_strength"))
import lab  # noqa: E402
import run_iter as ri  # noqa: E402
from ek_eval import annotations  # noqa: E402

KIND = "gtobj"
lab.LUNA_RUNS[KIND] = [(f"{HERE.name}/runs/upper", (KIND,))]
stable = json.loads((B / "20261101_S15P31E109-371_ek100_stable_view/selection_stable_dev.json").read_text(encoding="utf-8"))["clips"]
data = lab.dataset("dev")
src = {v: (stable[v]["video_id"], stable[v]["start_s"]) if v in stable else (v, 0.0) for v in data}
ann = annotations(sorted({x[0] for x in src.values()}))
stats = dict(runs=0, replaced=0, kept_no_annotation=0, changed_name=0, merged_changes=0)
for v in data:
    vid, s0 = src[v]; rows = sorted(lab.luna_rows(v, "b120f"), key=lambda r: int(r["t"])); i = 0; out = []
    while i < len(rows):
        j = i
        while j + 1 < len(rows) and rows[j + 1].get("object") == rows[i].get("object"):
            j += 1
        a0, a1 = int(rows[i]["t"]) + s0, int(rows[j]["t"]) + 1 + s0
        ov = collections.Counter()
        for a in ann[vid]:
            o = min(a1, a["stop"]) - max(a0, a["start"])
            if o > 0:
                ov[a["noun"]] += o
        name = ov.most_common(1)[0][0] if ov else None
        stats["runs"] += 1
        stats["replaced" if name else "kept_no_annotation"] += 1
        stats["changed_name"] += int(bool(name) and name != rows[i].get("object"))
        for r in rows[i:j + 1]:
            out.append(dict(r, object=name or r.get("object")))
        i = j + 1
    d = HERE / "runs" / "upper" / KIND / v; d.mkdir(parents=True, exist_ok=True)
    (d / "labels.json").write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
res = {}
for name, fn in (("ref", lambda v: ri.lfuse(v, ("b120f",))), ("gtobj", lambda v: ri.lfuse(v, (KIND,)))):
    s, c = lab.curve({v: fn(v) for v in data}, data, with_random=False); res[name] = dict(summary=s, curve=c); print(name, s, flush=True)
gain = round(res["gtobj"]["summary"]["main"] - res["ref"]["summary"]["main"], 4)
print("gain", gain, "stats", stats)
(HERE / "runs" / "upper_object.json").write_text(json.dumps(dict(gain=gain, stats=stats, results=res), ensure_ascii=False, indent=1), encoding="utf-8")
