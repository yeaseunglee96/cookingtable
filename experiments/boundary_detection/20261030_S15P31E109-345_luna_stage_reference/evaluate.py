"""S15P31E109-345: Luna 1fps 단계 라벨의 자기 일관성(천장)을 잰다. 모델 호출 없음.

사전 등록 4절의 계산을 그대로 한다.
- 두 실행(ref-a, ref-b)의 경계끼리 ±1·2·3초 micro F1. F1은 두 실행을 바꿔도 같다(일대일 최대 매칭).
- 같은 영상·같은 개수의 무작위 경계(1초 격자, 0초 제외) 200회와 비교한 무작위 F1 평균·상위 5%.
- 영상 단위 부트스트랩 2000회로 ±2초 micro F1의 95% 구간.
- 비교 행(정답 아님): 기존 AI100 Gemini 라벨 경계와 ref-a. AI100은 30초 계산 구간에서 잘린 경계가 섞여 있어
  30초 배수 ±1초 경계를 뺀 값도 함께 낸다.
실행: python evaluate.py --a ref-a --b ref-b  → runs/consistency_<a>_<b>.json
"""
import argparse
import csv
import json
import pathlib
import random
import sys

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parents[2]
AI100 = REPO / "data/ai_training_100_20261021"
sys.path.insert(0, str(REPO / "tools/boundary_eval"))
from boundary_eval import counts_metric, match_boundaries  # noqa: E402  공용 평가기(S15P31E109-270)

TOLS, SEED, N_RANDOM, N_BOOT = (1.0, 2.0, 3.0), 20261030, 200, 2000


def edges(path: pathlib.Path) -> list[float]:
    """run.py의 segments.csv: 행마다 new_step이 시작한 구간이다. 첫 구간 뒤의 시작 시각이 모두 경계다(이름이 같아도)."""
    with open(path, encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    return [float(r["start_s"]) for r in rows[1:]]


def run_edges(run: str, clip: str) -> list[float]:
    return edges(HERE / "runs" / run / clip[:12] / "segments.csv")


def ai100_edges(clip: dict) -> list[float]:
    """기존 AI100 라벨: 라벨이 바뀌는 구간 시작만(같은 라벨이 이어지면 경계 아님)."""
    with open(AI100 / clip["labels"], encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    return [float(b["start_s"]) for a, b in zip(rows, rows[1:]) if a["label"] != b["label"]]


def micro(pairs_by_clip: list[tuple[list[float], list[float]]], tol: float) -> dict:
    tp = fp = fn = 0
    for pred, ref in pairs_by_clip:
        m = len(match_boundaries(pred, ref, tol))
        tp, fp, fn = tp + m, fp + len(pred) - m, fn + len(ref) - m
    return counts_metric(tp, fp, fn)


def random_f1(pairs_by_clip, durations, tol, rng) -> list[float]:
    out = []
    for _ in range(N_RANDOM):
        fake = [(sorted(rng.sample(range(1, max(2, int(d))), min(len(p), max(1, int(d) - 1)))) if p else [], r)
                for (p, r), d in zip(pairs_by_clip, durations)]
        out.append(micro(fake, tol)["f1"])
    return out


def summary(pairs_by_clip, durations, rng) -> dict:
    res = {}
    for tol in TOLS:
        m = micro(pairs_by_clip, tol)
        rf = sorted(random_f1(pairs_by_clip, durations, tol, rng))
        res[f"tol_{tol:g}"] = {**m, "random_f1_mean": sum(rf) / len(rf), "random_f1_p95": rf[int(0.95 * len(rf))],
                               "gain_over_random": m["f1"] - sum(rf) / len(rf)}
    idx = list(range(len(pairs_by_clip)))
    boots = sorted(micro([pairs_by_clip[rng.choice(idx)] for _ in idx], 2.0)["f1"] for _ in range(N_BOOT))
    res["tol_2_bootstrap_95ci"] = [boots[int(0.025 * N_BOOT)], boots[int(0.975 * N_BOOT) - 1]]
    return res


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--a", default="ref-a")
    ap.add_argument("--b", default="ref-b")
    args = ap.parse_args()
    clips = json.loads((HERE / "selection.json").read_text(encoding="utf-8"))
    rng = random.Random(SEED)
    durations = [c["duration_s"] for c in clips]
    a = [run_edges(args.a, c["clip_sha256"]) for c in clips]
    b = [run_edges(args.b, c["clip_sha256"]) for c in clips]
    g = [ai100_edges(c) for c in clips]
    g30 = [[t for t in e if min(t % 30, 30 - t % 30) > 1.0] for e in g]
    minutes = sum(durations) / 60
    per_clip = []
    for c, ea, eb, eg in zip(clips, a, b, g):
        row = {"clip": c["clip_sha256"][:12], "duration_s": c["duration_s"], "a_boundaries": len(ea), "b_boundaries": len(eb),
               "ai100_boundaries": len(eg)}
        for tol in TOLS:
            row[f"f1_ab_tol_{tol:g}"] = micro([(eb, ea)], tol)["f1"]
        per_clip.append(row)
    out = {
        "runs": [args.a, args.b], "clips": len(clips), "minutes": round(minutes, 2),
        "density_per_min": {args.a: sum(map(len, a)) / minutes, args.b: sum(map(len, b)) / minutes,
                            "ai100_gemini": sum(map(len, g)) / minutes, "ai100_gemini_no30": sum(map(len, g30)) / minutes},
        "self_consistency": summary(list(zip(b, a)), durations, rng),
        "compare_ai100_gemini_vs_a": summary(list(zip(g, a)), durations, rng),
        "compare_ai100_gemini_no30_vs_a": summary(list(zip(g30, a)), durations, rng),
        "per_clip": per_clip,
        "note": "AI100 Gemini 라벨은 비교 행이며 정답이 아니다. 자기 일관성은 같은 설정 Luna 두 실행 사이의 값이다.",
    }
    path = HERE / "runs" / f"consistency_{args.a}_{args.b}.json"
    path.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    s = out["self_consistency"]
    print(json.dumps({"density": out["density_per_min"], "self_f1": {k: round(v["f1"], 3) for k, v in s.items() if k.startswith("tol_") and isinstance(v, dict)},
                      "ci95_tol2": s["tol_2_bootstrap_95ci"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
