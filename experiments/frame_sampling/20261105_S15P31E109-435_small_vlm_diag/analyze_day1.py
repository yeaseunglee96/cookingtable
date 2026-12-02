"""S15P31E109-435 1일차 판독의 형식·시간·기술 통계를 모은다. 품질(맞고 틀림)은 재지 않는다.

  python analyze_day1.py runs/pod_2b runs/pod_08b > runs/day1_summary.json
"""
import json
import pathlib
import statistics
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from vlm_read import VIS, first_json as extract_json  # noqa: E402  판독 때와 같은 파서로 실패 원인을 나눈다


def pct(xs, q):
    xs = sorted(xs)
    if not xs:
        return None
    k = (len(xs) - 1) * q
    lo, hi = int(k), min(int(k) + 1, len(xs) - 1)
    return round(xs[lo] + (xs[hi] - xs[lo]) * (k - lo), 2)


def cause(text, n_ids):
    """형식 실패 한 번의 원인을 하나로 분류한다."""
    if text is None:
        return "본문 없음"
    v = extract_json(text)
    if v is None:
        return "JSON 없음"
    if not isinstance(v, dict) or not isinstance(v.get("frames"), list):
        return "frames 목록 없음"
    rows = v["frames"]
    if any(not isinstance(r, dict) or r.get("id") is None for r in rows):
        return "id 누락"
    if len(rows) != n_ids:
        return f"행 수 다름"
    if any(r.get("visibility") not in VIS for r in rows):
        return "visibility 값 오류"
    return "id 불일치"


def run_stats(run):
    run = pathlib.Path(run)
    env = json.loads((run / "env.json").read_text(encoding="utf-8"))
    clips = sorted(p for p in run.iterdir() if p.is_dir() and (p / "summary.json").exists())
    S = [json.loads((c / "summary.json").read_text(encoding="utf-8")) for c in clips]
    calls = [x for c in clips for x in json.loads((c / "calls.json").read_text(encoding="utf-8"))]
    labels = [json.loads((c / "labels.json").read_text(encoding="utf-8")) for c in clips]
    win_gen = [sum(t["gen_s"] for t in x["tries"]) for x in calls]
    causes = {}
    for x in calls:
        for t in x["tries"]:
            if not t["ok"]:
                k = cause(t.get("text"), len(x["ts"]))
                causes[k] = causes.get(k, 0) + 1
    retried = [x for x in calls if len(x["tries"]) > 1]
    vis = {}
    for s in S:
        for k, v in s["visibility"].items():
            vis[k] = vis.get(k, 0) + v
    # 기술 통계: 창 안에서 서로 다른 verb 수(실패 창 제외). 반복 경향을 보는 값이며 품질이 아니다.
    uniq = []
    for lab in labels:
        for i in range(0, len(lab), env["window"]):
            w = [r for r in lab[i:i + env["window"]] if r["visibility"] != "failed"]
            if w:
                uniq.append(len({(r.get("verb") or "").strip().lower() for r in w}))
    secs = sum(s["seconds"] for s in S)
    wall = sum(s["wall_s"] for s in S)
    return {
        "run": run.name, "model": env["model"], "revision": env["revision"], "gpu": env["gpu"],
        "clips": len(S), "video_s": secs, "frames": sum(s["frames"] for s in S), "windows": len(calls),
        "failed_windows": sum(s["failed_windows"] for s in S),
        "retried_windows": len(retried),
        "recovered_by_retry": sum(1 for x in retried if x["ok"]),
        "hit_max_tries": sum(1 for x in calls for t in x["tries"] if t["hit_max"]),
        "fail_causes_per_try": dict(sorted(causes.items(), key=lambda kv: -kv[1])),
        "window_gen_s": {"p50": pct(win_gen, .5), "p95": pct(win_gen, .95), "max": round(max(win_gen), 2)},
        "out_tokens_per_window_mean": round(statistics.mean(sum(t["out_tokens"] for t in x["tries"]) for x in calls), 1),
        "wall_s": round(wall, 1), "wall_per_video_s": round(wall / secs, 3),
        "load_s": env.get("load_s"), "warmup_s": env.get("warmup_s"),
        "visibility_frames": vis,
        "distinct_verbs_per_window": {"mean": round(statistics.mean(uniq), 2), "p50": pct(uniq, .5),
                                       "share_1": round(sum(u == 1 for u in uniq) / len(uniq), 3), "n": len(uniq)},
        "per_clip": [{k: s[k] for k in ("clip", "seconds", "windows", "failed_windows", "retried_windows", "wall_s")} for s in S],
    }


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps([run_stats(r) for r in sys.argv[1:]], ensure_ascii=False, indent=1))
