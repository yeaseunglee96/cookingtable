"""D26 집계(모델 호출 없음). python sum_d26.py → 표 출력, runs/d26_summary.json"""
import json, pathlib

R = pathlib.Path(__file__).resolve().parent / "runs"
CARD = {"a": ("RTX PRO 6000", 2.49), "b": ("RTX PRO 4500", 0.72)}
out = {}
for x, (name, price) in CARD.items():
    d = json.loads((R / f"d26_serve_{x}.json").read_text(encoding="utf-8"))
    base = d["levels"][0]["wall_per_video_min_median"]
    mem = [int(l.split(",")[0]) for l in (R / f"d26_gpu_{x}.csv").read_text().splitlines() if l.strip()]
    rows, best = [], None
    for L in d["levels"]:
        ok = L["failures"] == 0 and L["wall_per_video_min_p95"] <= 2 * base
        best = L["concurrency"] if ok else best
        rows.append(dict(N=L["concurrency"], videos=L["videos"], failures=L["failures"], per_video_min_median=L["wall_per_video_min_median"], per_video_min_p95=L["wall_per_video_min_p95"],
                         request_median=L["request_median"], request_p95=L["request_p95"], throughput_x_realtime=L["throughput_video_s_per_s"],
                         usd_per_video_hour_at_full_load=round(price / L["throughput_video_s_per_s"], 4)))
    out[name] = dict(price_per_hour=price, load_s=d["load_s"], max_concurrency_rule=best, levels_tested=[L["concurrency"] for L in d["levels"]], gpu_mem_max_mib=max(mem), rows=rows)
    print(name, "load", d["load_s"], "max N", best, "mem", max(mem))
    for r in rows:
        print(r)
(R / "d26_summary.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
