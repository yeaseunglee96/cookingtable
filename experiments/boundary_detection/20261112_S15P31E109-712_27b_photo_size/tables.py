"""score.json → results.md에 넣을 표(마크다운)를 출력한다."""
import json, sys
S = json.load(open(sys.argv[1], encoding="utf-8"))
B = S["baseline_4_7_27b"]
V = [("g6", "(가) 6칸·640"), ("s1", "(다) 한 장씩·640"), ("g4", "(나) 4칸·896")]
V = [(k, n) for k, n in V if S.get(k, {}).get("measured")]
f = lambda x, d=3: "—" if x is None else f"{x:.{d}f}"
print("| | 4-7 27B(12칸·448) | " + " | ".join(n for _, n in V) + " |")
print("|---|---|" + "---|" * len(V))
rows = [
    ("완주(23편 중)", lambda x: str(x["complete"])),
    ("재료가 맞은 초의 비율, 주된 16편(맞은 초/분모)", lambda x: f'{f(x["team16"]["value"])} ({x["team16"]["hit"]}/{x["team16"]["den"]})'),
    ("보조 7편", lambda x: f(x["ek7"]["value"])),
    ("단계 수 / 사람 단계 수(16편)", lambda x: f(x["team16"]["steps_ratio"], 2)),
    ("단계 수 / 사람 단계 수(7편)", lambda x: f(x["ek7"]["steps_ratio"], 2)),
    ("한 편 처리 시간 가운데 값 / 최댓값(초)", lambda x: f'{f(x["time_s"]["median"], 1)} / {f(x["time_s"]["max"], 1)}'),
    ("120초 넘은 편수", lambda x: str(len(x["time_s"]["over_120"]))),
    ("판독 입력 토큰 가운데 값 / 최댓값", lambda x: f'{x["read_call"]["in_tokens_median"]:,} / {x["read_call"]["in_tokens_max"]:,}'),
    ("판독 출력 토큰 가운데 값", lambda x: f'{x["read_call"]["out_tokens_median"]:,}'),
    ("판독 호출 시간 가운데 값(초)", lambda x: f(x["read_call"]["seconds_median"], 1)),
    ("판독 답이 길이 한도에서 잘림(편)", lambda x: str(x["read_finish"].get("length", 0))),
]
for name, fn in rows:
    print(f"| {name} | {fn(B)} | " + " | ".join(fn(S[k]) for k, _ in V) + " |")
for s, lab in (("team16", "16편"), ("ek7", "7편")):
    print(f"| 4-7 27B와의 차이, {lab} [95% 구간] | — | " + " | ".join(
        f'{S[k][s]["minus_4_7_27b"]["diff"]:+.3f} [{S[k][s]["minus_4_7_27b"]["ci95"][0]:+.3f}, {S[k][s]["minus_4_7_27b"]["ci95"][1]:+.3f}]' for k, _ in V) + " |")
print()
print("영상별(재료 비율 / 단계 수 / 시간 초 / 판독 입력 토큰)")
print("| 영상 | 자료 | 사람 단계 | 4-7 27B | " + " | ".join(n for _, n in V) + " |")
print("|---|---|---|---|" + "---|" * len(V))
for v, b in B["per_video"].items():
    cell = lambda p: f'{f(p["value"], 2)} / {p["steps"]} / {f(p["time_s"], 1)} / {p["read_in_tokens"] or "—"}' + ("" if p["complete"] else " / 미완주")
    print(f'| {v} | {b["set"]} | {b["human_steps"]} | {cell(b)} | ' + " | ".join(cell(S[k]["per_video"][v]) for k, _ in V) + " |")
print()
print("GPU", json.dumps(S["gpu"], ensure_ascii=False))
for k, _ in V:
    print(k, "criteria", S[k]["criteria"], "states", S[k]["states"], "failed_calls", S[k]["failed_calls"], "tokens_all", S[k]["tokens_all_calls"])
