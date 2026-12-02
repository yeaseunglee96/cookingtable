"""전체 파이프라인 비교 2단계: 판독을 레시피 단계(S4 듬성 층)로 묶고 채점한다 (S15P31E109-480).

묶기 지시문은 402 4판·404 make_ref와 바이트 같은 `prompt_recipe.txt`, 로그 모양·정리 규칙(clean)도 402 dense.py와 같다.
판독 → 로그: 이웃 프레임의 (verb, object)가 같으면 한 줄로 합치고, 설명 칸에는 첫 프레임의 state를 쓴다.

  python day4_e2e/group.py luna <판독>...      Luna(gpt-6-luna 헤드리스)로 묶기 → runs/group_luna/<판독>/<클립>/steps.json
  python day4_e2e/group.py prompts <판독>...   서버 묶기용 지시문 파일만 만든다(→ group_vllm.py가 Pod에서 읽음)
  python day4_e2e/group.py score              404 레시피 단계 참조로 채점 → group_results.json

판독 이름: 0.8b_bf16, 2b_bf16, 2b_fp8, 27b_bf16 (fine.py와 같음)
참조: 404 레시피 단계(Luna 1초 판독으로 만든 AI 참조, 사람 검수 아님). Luna 묶기 경로는 참조와 같은 모델이라 유리하다.
"""
from __future__ import annotations

import json
import os
import pathlib
import sys
from concurrent.futures import ThreadPoolExecutor

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import fine as F  # noqa: E402
L = F.L
L402 = F.L402
sys.path.insert(0, str(L402))
import dense as D  # noqa: E402  clean·참조·일대일 매칭

PROMPT = (L402 / "prompt_recipe.txt").read_text(encoding="utf-8")
RUNS = HERE / "runs"


def log_text(rows, n):
    lines, cur = [], None
    for r in rows:
        if r.get("visibility") == "failed" or not (r.get("verb") or r.get("object")):
            continue
        k, t = F.key(r), int(r["t"])
        if cur and cur["key"] == k:
            cur["e"] = min(n, t + 3)
        else:
            if cur:
                lines.append(cur)
            cur = dict(key=k, s=t, e=min(n, t + 3), verb=str(r.get("verb") or ""), obj=str(r.get("object") or ""), desc=str(r.get("state") or ""))
    if cur:
        lines.append(cur)
    return "\n".join(f"{x['s']}-{x['e']} | {x['verb']} {x['obj']} | {x['desc']}" for x in lines)


def prompt_of(name, v, n):
    return PROMPT.replace("{LOG}", log_text(F.rows_of(name, v), n)).replace("{N}", str(n))


def luna_one(name, v, n):
    out = RUNS / "group_luna" / name / v
    if (out / "steps.json").exists():
        return
    recs, value = [], None
    for attempt in range(2):
        value, rec = L.ask(out / f"try{attempt}", prompt_of(name, v, n), [])
        recs.append(rec)
        if isinstance(value, dict) and value.get("steps"):
            break
    steps = D.clean((value or {}).get("steps", []) if isinstance(value, dict) else [], n)
    res = dict(clip=v, reader=name, grouper="luna", n=n, steps=steps, ok=bool(value), calls=recs)
    (out / "steps.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(name, v, f"단계 {len(steps)}", flush=True)


def score():
    R = D.ref()
    rows = {}
    arms = {}
    for d in sorted(RUNS.glob("group_*/*")):
        if d.is_dir():
            arms[f"{d.parent.name.replace('group_', '')}:{d.name}"] = d
    for arm, d in arms.items():
        preds, calls, wait = {}, 0, 0.0
        for v in L.CLIPS:
            f = d / v / "steps.json"
            if not f.exists():
                continue
            s = json.loads(f.read_text(encoding="utf-8"))
            preds[v] = [x["start"] - 0.5 for x in s["steps"][1:]]
            calls += len(s.get("calls", []))
            wait += sum(c.get("elapsed_s", 0) or 0 for c in s.get("calls", []))
        if len(preds) < len(L.CLIPS):
            rows[arm] = dict(status=f"미완료 {len(preds)}/{len(L.CLIPS)}")
            continue
        out = dict(calls=calls, wait_s=round(wait, 1))
        for tol in (2.0, 5.0):
            tp = k = nr = 0
            for v in L.CLIPS:
                ref = R[v]["boundaries"]
                tp += L.match(preds[v], ref, tol); k += len(preds[v]); nr += len(ref)
            P, Rc, F1 = F.prf(tp, k, nr)
            out[f"tol{int(tol)}"] = dict(precision=P, recall=Rc, f1=F1, k=k, nref=nr)
        rows[arm] = out
    (HERE / "group_results.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    print("| 묶기:판독 | 단계 경계 수 | precision | recall | F1 ±2초 | F1 ±5초 | 묶기 호출 · 대기 초 |")
    print("|---|---:|---:|---:|---:|---:|---|")
    for arm, r in rows.items():
        if "status" in r:
            print(f"| {arm} | {r['status']} |"); continue
        a, b = r["tol2"], r["tol5"]
        print(f"| {arm} | {a['k']} | {a['precision']} | {a['recall']} | {a['f1']} | {b['f1']} | {r['calls']} · {r['wait_s']} |")


def main():
    cmd, names = sys.argv[1], sys.argv[2:]
    R = D.ref()
    if cmd == "luna":
        jobs = [(nm, v, R[v]["n"]) for nm in names for v in L.CLIPS]
        with ThreadPoolExecutor(int(os.environ.get("LOOP_WORKERS", "4"))) as pool:
            list(pool.map(lambda a: luna_one(*a), jobs))
    elif cmd == "prompts":
        out = {f"{nm}|{v}": dict(reader=nm, clip=v, n=R[v]["n"], prompt=prompt_of(nm, v, R[v]["n"])) for nm in names for v in L.CLIPS}
        (HERE / "group_prompts.json").write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
        print(len(out), "지시문")
    elif cmd == "score":
        score()


if __name__ == "__main__":
    main()
