"""양자화 비교 집계 (S15P31E109-435 2일차, preregistration.md 5절). 모델 호출 없음.

  python day2_quant/compare.py --runs day2_quant/runs/pro6000

- 같은 크기 BF16과의 프레임 단위 일치율(verb·object·state·visibility, 넷 다), 다른 창 수
- 잡음 바닥(2B BF16 대 2B BF16 반복), HF·vLLM 동등성(1일차 HF pod_2b 대 2B vLLM BF16)
- 자원·시간 표(summary.json, vLLM 로그)
- 확인 카드: BF16과 다른 창 중 클립마다 2장, sha256("435-C|비교|클립|창 시작초") 순. A/B는 가린다.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import re

HERE = pathlib.Path(__file__).resolve().parent
FIELDS = ("verb", "object", "state", "visibility")
PAIRS = [  # (비교 이름, 기준, 대상 후보들) 대상은 있는 것 하나를 쓴다. 기준과 대상은 같은 Pod(같은 기계)에서 읽은 것을 우선한다
    ("noise_2b_same_pod", "2b_bf16_p1", ["2b_bf16_rep_p1"]),        # 1차 Pod: BF16 대 BF16 반복(순서 섞음)
    ("noise_2b_cross_pod_p1_p3", "2b_bf16_p1", ["2b_bf16"]),         # 다른 기계의 BF16끼리
    ("noise_2b_cross_pod_p2_p3", "2b_bf16_p2", ["2b_bf16"]),
    ("2b_fp8", "2b_bf16", ["2b_fp8"]),                                # 3차 Pod 안
    ("2b_w4a16", "2b_bf16", ["2b_w4a16"]),                            # 3차 Pod 안
    ("2b_fp8_online_vision_too", "2b_bf16_p1", ["2b_fp8_online_p1"]), # 등록 범위 위반(비전까지 FP8), 참고만
    ("27b_fp8", "27b_bf16", ["27b_fp8"]),                             # 2차 Pod 안
    ("27b_int4", "27b_bf16", ["27b_int4"]),
    ("08b_fp8", "08b_bf16", ["08b_fp8"]),                             # 2차 대 3차(다른 기계)
    ("noise_08b_cross_pod", "08b_bf16_p1", ["08b_bf16"]),
    ("2b_vs_27b_bf16", "27b_bf16", ["2b_bf16_p2"]),                   # 크기 차이(같은 2차 Pod). 누가 맞는지는 아님
]
CARD_PAIRS = ["2b_fp8", "2b_w4a16", "27b_int4"]


def norm(x):
    return str(x or "").strip().lower()


def load_vllm(d):
    wins = {}
    for line in (d / "outputs.jsonl").read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        wins[(r["clip"], r["t0"])] = r
    return wins


def load_hf_day1(d):
    wins = {}
    for p in sorted(d.glob("ai100-*/labels.json")):
        clip = p.parent.name
        rows = json.loads(p.read_text(encoding="utf-8"))
        for i in range(0, len(rows), 8):
            wins[(clip, rows[i]["t"])] = dict(clip=clip, t0=rows[i]["t"], rows=rows[i:i + 8], ok=rows[i]["visibility"] != "failed")
    return wins


def agree(a, b):
    keys = sorted(set(a) & set(b))
    n = 0
    hit = {f: 0 for f in FIELDS}
    hit["all4"] = 0
    diff_wins = []
    for k in keys:
        ra, rb = a[k]["rows"], b[k]["rows"]
        same_win = True
        for x, y in zip(ra, rb):
            n += 1
            eq = {f: norm(x[f]) == norm(y[f]) for f in FIELDS}
            for f in FIELDS:
                hit[f] += eq[f]
            hit["all4"] += all(eq.values())
            same_win &= all(eq.values())
        if not same_win:
            diff_wins.append(k)
    return dict(windows=len(keys), frames=n, **{f"{f}_rate": round(hit[f] / n, 4) for f in hit},
                diff_windows=len(diff_wins)), diff_wins


def vllm_log(p):
    t = p.read_text(encoding="utf-8", errors="replace") if p.exists() else ""
    m1 = re.search(r"Model loading took ([\d.]+) GiB", t)
    m2 = re.search(r"Maximum concurrency for [\d,]+ tokens per request: ([\d.]+)x", t)
    m3 = re.search(r"GPU KV cache size: ([\d,]+) tokens", t)
    return dict(weights_gib=float(m1.group(1)) if m1 else None, max_concurrency=float(m2.group(1)) if m2 else None,
                kv_tokens=int(m3.group(1).replace(",", "")) if m3 else None)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", required=True, help="Pod 결과 폴더(태그별 하위 폴더와 logs/)")
    args = ap.parse_args()
    root = pathlib.Path(args.runs)
    runs = {d.name: load_vllm(d) for d in sorted(root.iterdir()) if (d / "outputs.jsonl").exists()}
    res = dict(runs=sorted(runs), resources={}, agreement={}, cards={})
    for tag in runs:
        s = json.loads((root / tag / "summary.json").read_text(encoding="utf-8"))
        res["resources"][tag] = dict(**vllm_log(root / "logs" / f"read_{tag}.log"), load_s=s["load_s"],
                                     latency_p50_s=s["latency"]["p50_s"], latency_p95_s=s["latency"]["p95_s"],
                                     total_s=s["throughput"]["total_s"], windows_per_min=s["throughput"]["windows_per_min"],
                                     failed_final=s["format"]["failed_final"], failed_first=s["format"]["failed_first"],
                                     hit_max=s["format"]["hit_max"], util_throughput=s["gpu"].get("throughput", {}).get("util_mean"))
    diffs = {}
    for name, base, cands in PAIRS:
        tgt = next((c for c in cands if c in runs), None)
        if base not in runs or tgt is None:
            res["agreement"][name] = "미실행"
            continue
        a, d = agree(runs[base], runs[tgt])
        res["agreement"][name] = dict(base=base, target=tgt, **a)
        diffs[name] = (base, tgt, d)
    hf = HERE.parent / "runs" / "pod_2b"
    if "2b_bf16_p1" in runs and hf.exists():
        a, _ = agree(load_hf_day1(hf), runs["2b_bf16_p1"])
        res["agreement"]["hf_day1_vs_vllm_2b"] = dict(base="1일차 HF pod_2b(PRO 4500)", target="2b_bf16_p1", **a)
    # 확인 카드
    cards, key = [], []
    for name in CARD_PAIRS:
        if name not in diffs:
            res["cards"][name] = "미실행"
            continue
        base, tgt, d = diffs[name]
        byclip = {}
        for clip, t0 in d:
            byclip.setdefault(clip, []).append(t0)
        picked = []
        for clip in sorted(byclip):
            ts = sorted(byclip[clip], key=lambda t: hashlib.sha256(f"435-C|{name}|{clip}|{t}".encode()).hexdigest())
            picked += [(clip, t) for t in ts[:2]]
        res["cards"][name] = len(picked)
        for clip, t in picked:
            h = hashlib.sha256(f"435-C|{name}|{clip}|{t}|ab".encode()).hexdigest()
            a_is_base = int(h[0], 16) % 2 == 0
            ra, rb = runs[base][(clip, t)]["rows"], runs[tgt][(clip, t)]["rows"]
            cid = f"{name}-{clip[-12:]}-{t:05d}"
            cards.append(dict(card=cid, clip=clip, window_start_s=t, seconds=[r["t"] for r in ra],
                              A=ra if a_is_base else rb, B=rb if a_is_base else ra))
            key.append(dict(card=cid, A=base if a_is_base else tgt, B=tgt if a_is_base else base))
    out = root / "compare"
    out.mkdir(exist_ok=True)
    (out / "compare.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    (out / "cards.json").write_text(json.dumps(cards, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    (out / "cards_key.json").write_text(json.dumps(key, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    print(json.dumps(res, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
