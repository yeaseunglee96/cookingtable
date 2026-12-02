"""카드별 서빙 표(모델 호출 없음). 비용 = 시간당 단가 ÷ 분당 창(최대) × 150창(영상 1시간)."""
import json, glob, re, pathlib
PRICE = {"4090": 0.89, "pro4000": 0.57, "l4": 0.59}
rows = []
for f in sorted(glob.glob("day3_serving/runs/*/*/summary.json")):
    p = pathlib.Path(f); card = p.parts[-3]
    s = json.loads(p.read_text(encoding="utf-8"))
    log = (p.parents[1] / "logs" / f"bench_{s['tag']}.log").read_text(encoding="utf-8", errors="replace")
    w = re.search(r"Model loading took ([\d.]+) GiB", log); m = re.search(r"Maximum concurrency for [\d,]+ tokens per request: ([\d.]+)x", log)
    L = {l["concurrency"]: l for l in s["levels"]}
    best = max(l["windows_per_min"] for l in s["levels"])
    rows.append(dict(card=card, tag=s["tag"], load_s=s["load_s"], weights_gib=float(w.group(1)) if w else None, max_conc=float(m.group(1)) if m else None,
                     wall={n: L[n]["wall_p50_s"] for n in L}, best_wpm=best, ok=sum(l["ok"] for l in s["levels"]), n=sum(l["n_total"] for l in s["levels"]),
                     mem_max_mib=s["mem_max_mib"], cost_per_video_hour=round(PRICE[card] / 60 / best * 150, 4), price=PRICE[card]))
pathlib.Path("day3_serving/serving_table.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
print("| 카드(시간당) | 조건 | 시작 초 | 가중치 GiB | 동시 처리 한도* | 동시 1 | 동시 4 | 동시 16 | 동시 64 | 분당 창(최대) | 형식 성공 | 최대 사용 MiB | 영상 1시간 비용 |")
print("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|")
for r in rows:
    c = [str(r["wall"].get(n, "–")) for n in (1, 4, 16, 64)]
    print(f"| {r['card']}({r['price']}) | {r['tag']} | {r['load_s']} | {r['weights_gib']} | {r['max_conc']} | " + " | ".join(c) + f" | {r['best_wpm']} | {r['ok']}/{r['n']} | {r['mem_max_mib']} | {r['cost_per_video_hour']} |")
