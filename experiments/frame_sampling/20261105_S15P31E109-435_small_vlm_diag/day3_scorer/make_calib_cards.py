"""채점기 교정 카드 40쌍을 만든다 (S15P31E109-479, Codex 합의 2026-11-06). 모델 호출 없음.

같은 프레임을 두 실행이 서로 다르게 쓴 쌍(verb·object·state 중 한 칸)을 개발10 판독 캐시에서 모은다.
후보 바구니 4개에 10쌍씩 넣는다. 바구니는 **규칙으로 붙인 후보 분류이며 정답이 아니다**. 사람이 판정한다.

  동의어 후보: 단어 원형(끝의 s·ing·ed 제거)이 같거나, 한쪽이 다른 쪽을 그대로 포함하지 않으면서 길이가 짧은 표현 차이
  포함 후보: 한 표현이 다른 표현을 단어 단위로 포함 (예: pan / frying pan)
  가림·모호 후보: visibility가 서로 다르거나 한쪽이 uncertain·not_visible·failed
  다름 후보: 위에 해당하지 않는 나머지

제외: 양자화 확인 카드 60장(`../day2_quant/runs/merged/compare/cards.json`)과 같은 (클립, 창 시작초)
고르기: 바구니마다 sha256("435-S-calib|바구니|클립|초|칸|A|B") 순. 같은 창에서 2쌍 넘게 뽑지 않는다.

  python day3_scorer/make_calib_cards.py
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import re

HERE = pathlib.Path(__file__).resolve().parent
MERGED = HERE.parent / "day2_quant" / "runs" / "merged"
RUNS = ["2b_bf16", "2b_bf16_p1", "2b_bf16_rep_p1", "2b_bf16_p2", "2b_fp8", "27b_bf16", "27b_fp8"]  # 형식이 안정된 실행만
FIELDS = ("verb", "object", "state")


def norm(x):
    return re.sub(r"\s+", " ", str(x or "").strip().lower())


def stem(w):
    for suf in ("ing", "ed", "es", "s"):
        if w.endswith(suf) and len(w) > len(suf) + 2:
            w = w[: -len(suf)]
            if suf in ("ing", "ed") and len(w) > 3 and w[-1] == w[-2] and w[-1] not in "aeiouls":
                w = w[:-1]  # chopp → chop, stirr → stir
            return w
    return w


def bucket(a, b, va, vb):
    if va != vb or {va, vb} & {"uncertain", "not_visible", "failed"}:
        return "occlusion"
    ta, tb = a.split(), b.split()
    if " ".join(map(stem, ta)) == " ".join(map(stem, tb)):
        return "synonym"
    if set(ta) < set(tb) or set(tb) < set(ta):
        return "inclusion"
    return "different"


def main():
    excl = {(c["clip"], c["window_start_s"]) for c in json.loads((MERGED / "compare" / "cards.json").read_text(encoding="utf-8"))}
    runs = {}
    for r in RUNS:
        runs[r] = {(o["clip"], o["t0"]): o for o in map(json.loads, (MERGED / r / "outputs.jsonl").read_text(encoding="utf-8").splitlines())}
    cand = {k: [] for k in ("synonym", "inclusion", "occlusion", "different")}
    seen = set()
    for i, ra in enumerate(RUNS):
        for rb in RUNS[i + 1:]:
            for key, wa in runs[ra].items():
                if key in excl or key not in runs[rb]:
                    continue
                wb = runs[rb][key]
                if not (wa["ok"] and wb["ok"]):
                    continue
                for fa, fb in zip(wa["rows"], wb["rows"]):
                    for f in FIELDS:
                        a, b = norm(fa[f]), norm(fb[f])
                        if not a or not b or a == b:
                            continue
                        sig = (key[0], fa["t"], f, min(a, b), max(a, b))
                        if sig in seen:
                            continue
                        seen.add(sig)
                        bk = bucket(a, b, fa["visibility"], fb["visibility"])
                        cand[bk].append(dict(clip=key[0], window_start_s=key[1], t=fa["t"], field=f, a=a, b=b, run_a=ra, run_b=rb,
                                             vis_a=fa["visibility"], vis_b=fb["visibility"]))
    cards, key_rows = [], []
    for bk, items in cand.items():
        items.sort(key=lambda c: hashlib.sha256(f"435-S-calib|{bk}|{c['clip']}|{c['t']}|{c['field']}|{c['a']}|{c['b']}".encode()).hexdigest())
        per_win, picked = {}, []
        for c in items:
            w = (c["clip"], c["window_start_s"])
            if per_win.get(w, 0) >= 2:
                continue
            per_win[w] = per_win.get(w, 0) + 1
            picked.append(c)
            if len(picked) == 10:
                break
        for c in picked:
            cid = "calib-" + hashlib.sha256(f"{c['clip']}|{c['t']}|{c['field']}|{c['a']}|{c['b']}".encode()).hexdigest()[:10]
            cards.append(dict(card=cid, clip=c["clip"], t=c["t"], frame=f"{c['clip']}/{c['t']:05d}.jpg", field=c["field"],
                              A=c["a"], B=c["b"], vis_A=c["vis_a"], vis_B=c["vis_b"]))
            key_rows.append(dict(card=cid, candidate_bucket=bk, run_a=c["run_a"], run_b=c["run_b"]))
    cards.sort(key=lambda c: c["card"])  # 바구니 순서가 드러나지 않게 카드 ID 순으로 섞는다
    out = HERE / "calib"
    out.mkdir(exist_ok=True)
    (out / "cards_calib40.json").write_text(json.dumps(cards, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    (out / "cards_calib40_key.json").write_text(json.dumps(key_rows, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    stats = {k: len(v) for k, v in cand.items()}
    (out / "candidate_pool_stats.json").write_text(json.dumps(dict(pool=stats, picked={k: sum(r["candidate_bucket"] == k for r in key_rows) for k in cand},
                                                                   excluded_windows=len(excl), runs=RUNS), ensure_ascii=False, indent=1),
                                                  encoding="utf-8", newline="\n")
    print(json.dumps(stats, ensure_ascii=False), len(cards), "장")
    for c, k in list(zip(cards, sorted(key_rows, key=lambda r: r["card"])))[:12]:
        print(k["candidate_bucket"], c["field"], "|", c["A"], "|", c["B"], "|", c["vis_A"], c["vis_B"])


if __name__ == "__main__":
    main()
