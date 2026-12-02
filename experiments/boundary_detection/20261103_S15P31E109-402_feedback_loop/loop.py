"""VLM 품질 관리 피드백 루프(S15P31E109-402). 정의는 preregistration.md.

  python loop.py run [클립 ...]    CLIPS(개발 10클립) 또는 지정 클립에 루프를 돌린다 → runs/<RUN>/<클립>/
  python loop.py score             runs/<RUN>의 결과를 f5 Luna 기준 경계와 비교 → runs/<RUN>/results.json

흐름: Gemma 임베딩(1초 1장) → KTS 기본 분할(분당 BASE_D개) → Luna 구간 라벨 → Luna 맥락 분석(라벨 순서만)
→ 문제 구간에만 KTS 경계 수를 한 단계씩 늘려 재분할 → 새 작은 구간만 재라벨 → 걸리면 채택 → 맥락 분석 다시.
"""
from __future__ import annotations

import json
import os
import pathlib
import random
import re
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
WS = pathlib.Path(os.environ.get("WS", HERE.parents[3]))  # 작업 폴더(팀 저장소 worktree들의 부모)
EMB = pathlib.Path(os.environ.get("EGEMMA_DIR", WS / "S15P31E109-400-egemma/experiments/boundary_detection/20261103_S15P31E109-400_ai100_egemma/emb"))
FRAMES = WS / "shared-data/ai100/frames_1fps_640"
CACHE = WS / "shared-data/ai100/loop402"  # 448px 축소 프레임(저장소 밖)
F5 = WS / "S15P31E109-luna-ref-bench/experiments/boundary_detection/20261102_ai100_luna_reference_benchmark"
CODEX = pathlib.Path(os.environ["APPDATA"]) / "npm/node_modules/@openai/codex/bin/codex.js"
MODEL = "gpt-6-luna"
RUN = os.environ.get("LOOP_RUN", "dev10_v1")

# 개발 10클립: S15P31E109-400 장효준 몫 중 개발 분할, 1~30분, 긴 순서(30분 넘는 1개는 호출 비용 때문에 제외)
CLIPS = ["ai100-886cc7d97a57", "ai100-58f1dc67930d", "ai100-bfb2511bda67", "ai100-d4fdd2125c99", "ai100-28fc50c99abf",
         "ai100-8284ba8a664c", "ai100-adef4ef8b4ba", "ai100-b50c4ff11275", "ai100-bcf4b4eacff3", "ai100-499881c091ea"]
CFG = dict(base_d=2, min_len=2, frames_per_seg=3, width=448, seg_batch=40, max_steps=3, max_rounds=3, relabel_frac=0.3)
LEAN_DISABLE = ("apps", "browser_use", "browser_use_external", "browser_annotation_api", "computer_use", "image_generation",
                "multi_agent", "plugins", "remote_plugin", "shell_tool", "unified_exec", "unified_exec_tty", "sleep_tool",
                "tool_suggest", "skill_search", "goals", "view_image", "hooks", "in_app_browser", "shell_snapshot")
QUOTA = re.compile(r"rate.limit|usage.limit|quota|insufficient.quota|unauthorized|authentication|\b401\b|\b429\b", re.I)
STOP = threading.Event()
PROMPT_SEG = (HERE / "prompt_segments.txt").read_text(encoding="utf-8")
PROMPT_CTX = (HERE / "prompt_context.txt").read_text(encoding="utf-8")


# ---------- KTS (345 s1bench kts_boundaries와 같은 동적 계획, 코사인 Gram) ----------

def kts(feats: np.ndarray, k: int, min_len: int) -> list[int]:
    """feats를 k개 경계(k+1 구간)로 나눈 경계 프레임 번호(새 구간의 첫 프레임)."""
    n = len(feats)
    k = min(k, n // min_len - 1)
    if k <= 0:
        return []
    gram = feats @ feats.T
    prefix = np.zeros((n + 1, n + 1))
    prefix[1:, 1:] = gram.cumsum(0).cumsum(1)
    coh = np.full((n + 1, n + 1), -np.inf)
    for j in range(min_len, n + 1):
        ii = np.arange(0, j - min_len + 1)
        coh[ii, j] = (prefix[j, j] - prefix[ii, j] - prefix[j, ii] + prefix[ii, ii]) / (j - ii)
    dp = np.full((k + 2, n + 1), -np.inf)
    back = np.full((k + 2, n + 1), -1, np.int64)
    dp[0, 0] = 0.0
    for s in range(1, k + 2):
        for j in range(s * min_len, n + 1):
            ii = np.arange((s - 1) * min_len, j - min_len + 1)
            vals = dp[s - 1, ii] + coh[ii, j]
            b = int(np.argmax(vals))
            dp[s, j], back[s, j] = vals[b], ii[b]
    j, out = n, []
    for s in range(k + 1, 0, -1):
        j = int(back[s, j])
        if j > 0:
            out.append(j)
    return sorted(out)


# ---------- Luna 헤드리스 호출 (369 run_luna.ask와 같은 방식) ----------

def first_json(text: str):
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
    return json.JSONDecoder().raw_decode(text[text.index("{"):])[0]


def ask(folder: pathlib.Path, prompt: str, images: list[pathlib.Path]):
    if STOP.is_set():
        raise RuntimeError("quota/auth로 중단")
    folder.mkdir(parents=True, exist_ok=True)
    cwd = pathlib.Path(os.environ.get("TEMP", "C:/Windows/Temp")) / "codex_lean_cwd"
    cwd.mkdir(exist_ok=True)
    args = ["node", str(CODEX), "exec", "-", "--skip-git-repo-check", "--ignore-user-config", "-m", MODEL, "--json",
            "-c", f"model_instructions_file={HERE / 'lean_instructions.txt'}"]
    for f in LEAN_DISABLE:
        args += ["--disable", f]
    if images:
        args += ["-i", ",".join(str(p) for p in images)]
    t0 = time.monotonic()
    res = subprocess.run(args, input=prompt, text=True, encoding="utf-8", capture_output=True, cwd=cwd)
    (folder / "prompt.txt").write_text(prompt, encoding="utf-8")
    events = []
    for line in res.stdout.splitlines():
        try:
            events.append(json.loads(line))
        except json.JSONDecodeError:
            pass
    msgs = [e["item"]["text"] for e in events if e.get("item", {}).get("type") == "agent_message"]
    errs = " ".join(str(e) for e in events if e.get("type") in ("error", "turn.failed")) + " " + res.stderr
    if QUOTA.search(errs) and (res.returncode != 0 or not msgs):
        STOP.set()
    usage = next((e.get("usage") for e in events if e.get("type") == "turn.completed"), None)
    rec = dict(images=len(images), elapsed_s=round(time.monotonic() - t0, 2), returncode=res.returncode, usage=usage,
               requested_model=MODEL, actual_runtime_model=None, actual_runtime_model_missing_reason="codex exec 이벤트에 실제 모델 식별이 없음")
    value = None
    if res.returncode == 0 and msgs:
        try:
            value = first_json(msgs[-1])
        except (ValueError, json.JSONDecodeError):
            rec["parse_error"] = True
    if value is None:
        (folder / "stderr.txt").write_text(res.stderr[-5000:], encoding="utf-8")
    (folder / "answer.json").write_text(json.dumps(value, ensure_ascii=False, indent=1), encoding="utf-8")
    (folder / "receipt.json").write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
    return value, rec


# ---------- 구간 라벨·맥락 분석 ----------

def frame448(v: str, t: int) -> pathlib.Path:
    q = CACHE / v / f"{t:05d}.jpg"
    if not q.exists():
        from PIL import Image
        q.parent.mkdir(parents=True, exist_ok=True)
        im = Image.open(FRAMES / v / f"{t:05d}.jpg")
        w = CFG["width"]
        im.resize((w, round(im.height * w / im.width / 2) * 2), Image.LANCZOS).save(q, quality=85)
    return q


def pick_frames(s: int, e: int) -> list[int]:
    m = CFG["frames_per_seg"]
    if e - s <= m:
        return list(range(s, e))
    return sorted({int(round(x)) for x in np.linspace(s + 0.5, e - 1.5, m)})


class Clip:
    def __init__(self, v: str, out: pathlib.Path):
        self.v, self.out = v, out
        self.feats = np.load(EMB / f"{v}.npy").astype(np.float64)
        self.n = len(self.feats)
        self.calls = []  # 영수증
        self.ncall = 0
        self.items: list[str] = []

    def call(self, kind: str, prompt: str, images):
        self.ncall += 1
        value, rec = ask(self.out / "calls" / f"{self.ncall:03d}_{kind}", prompt, images)
        self.calls.append(dict(kind=kind, **rec, ok=value is not None))
        return value

    def label(self, segs: list[dict], tag: str) -> None:
        """segs 각각에 verb/object/desc/mixed를 채운다(seg_batch개씩, 앞 라벨 요약을 넘겨 맥락 유지)."""
        for i in range(0, len(segs), CFG["seg_batch"]):
            part = segs[i:i + CFG["seg_batch"]]
            imgs, lay = [], []
            for sg in part:
                ts = pick_frames(sg["s"], sg["e"])
                lay.append(f"segment {sg['id']} ({sg['s']}-{sg['e']} s): images {len(imgs) + 1}-{len(imgs) + len(ts)} at t={ts}")
                imgs += [frame448(self.v, t) for t in ts]
            body = PROMPT_SEG.replace("{N}", str(len(part))).replace("{LAYOUT}", "\n".join(lay))
            if self.items:
                body = "Item names used earlier in this video: " + ", ".join(self.items[-60:]) + "\n\n" + body
            got = {}
            for attempt in range(2):
                ans = self.call(f"label_{tag}", body, imgs)
                rows = (ans or {}).get("segments") if isinstance(ans, dict) else None
                if rows:
                    got = {int(r["id"]): r for r in rows if "id" in r}
                if all(sg["id"] in got for sg in part):
                    break
            for sg in part:
                r = got.get(sg["id"], {})
                sg.update(verb=str(r.get("verb", "")), object=str(r.get("object", "")).lower().strip(),
                          desc=str(r.get("desc", "")), mixed=bool(r.get("mixed", False)), labeled=bool(r))
                if sg["object"] and sg["object"] not in self.items:
                    self.items.append(sg["object"])

    def context(self, segs: list[dict], tag: str) -> dict:
        lines = "\n".join(f"{sg['id']} | {sg['s']}-{sg['e']} | {sg.get('verb', '')} {sg.get('object', '')} | {sg.get('desc', '')} | "
                          f"mixed={str(sg.get('mixed', False)).lower()}" for sg in segs)
        ans = self.call(f"context_{tag}", PROMPT_CTX.replace("{SEGMENTS}", lines), [])
        if not isinstance(ans, dict):
            return {"recipe": [], "problems": [], "failed": True}
        ids = {sg["id"] for sg in segs}
        probs = [p for p in ans.get("problems", []) if isinstance(p, dict) and p.get("type") in ("missing", "mixed", "redundant", "order")]
        for p in probs:
            p["ids"] = [int(i) for i in p.get("ids", []) if str(i).lstrip("-").isdigit() and int(i) in ids]
        return {"recipe": ans.get("recipe", []), "problems": [p for p in probs if p["ids"]]}


def same(a: dict, b: dict) -> bool:
    return a.get("verb") == b.get("verb") and a.get("object") == b.get("object")


def renumber(segs):
    for i, sg in enumerate(segs):
        sg["id"] = i + 1
    return segs


def run_clip(v: str) -> dict:
    out = HERE / "runs" / RUN / v
    if (out / "result.json").exists():
        return json.loads((out / "result.json").read_text(encoding="utf-8"))
    out.mkdir(parents=True, exist_ok=True)
    c, t0 = Clip(v, out), time.monotonic()
    k0 = max(1, round(CFG["base_d"] * c.n / 60))
    cuts = kts(c.feats, k0, CFG["min_len"])
    edges = [0] + cuts + [c.n]
    segs = renumber([dict(s=a, e=b, steps=0, origin="base") for a, b in zip(edges[:-1], edges[1:])])
    c.label(segs, "base")
    base_segs = [dict(sg) for sg in segs]
    budget = max(1, int(CFG["relabel_frac"] * len(segs)))  # 영상당 재검출로 새로 라벨할 구간 수 상한
    used, rounds, no_signal = 0, [], []
    ctx = c.context(segs, "r0")
    first_ctx = ctx
    for r in range(1, CFG["max_rounds"] + 1):
        probs = ctx["problems"]
        if not probs or used >= budget:
            break
        log = dict(round=r, problems=probs, merged=[], split=[], tried=[])
        byid = {sg["id"]: sg for sg in segs}
        # 1) 과잉 분할: 옆 구간이 같은 동작·대상이면 합친다(호출 없음)
        merge_ids = {i for p in probs if p["type"] == "redundant" for i in p["ids"]}
        # 2) 빠진 단계·섞인 구간: 그 구간만 나눌 대상. 순서 모순은 나누지 않고 사람 확인 목록에 올린다(smoke에서 2초 조각으로 과분할됨)
        for p in probs:
            if p["type"] == "order":
                no_signal.extend(dict(round=r, s=byid[i]["s"], e=byid[i]["e"], reason="order") for i in p["ids"])
        targets = sorted({i for p in probs if p["type"] in ("missing", "mixed") for i in p["ids"]})
        targets = [i for i in targets if byid[i]["e"] - byid[i]["s"] >= 2 * CFG["min_len"] and byid[i]["steps"] < CFG["max_steps"]]
        # 점진 재검출: 단계(경계 수)를 하나씩 늘려 가며, 걸린 구간은 빠지고 안 걸린 구간만 다음 단계로
        pending = {i: byid[i]["steps"] for i in targets}
        accepted = {}
        while pending and used < budget:
            trial = []
            for i, st in list(pending.items()):
                sg = byid[i]
                k = st + 1
                if k > CFG["max_steps"]:
                    no_signal.append(dict(round=r, s=sg["s"], e=sg["e"], reason="max_steps"))
                    del pending[i]
                    continue
                local = kts(c.feats[sg["s"]:sg["e"]], k, CFG["min_len"])
                if not local:
                    no_signal.append(dict(round=r, s=sg["s"], e=sg["e"], reason="too_short"))
                    del pending[i]
                    continue
                ed = [sg["s"]] + [sg["s"] + x for x in local] + [sg["e"]]
                subs = [dict(s=a, e=b, id=10000 * i + j + 1, parent=i) for j, (a, b) in enumerate(zip(ed[:-1], ed[1:]))]
                trial.append((i, k, subs))
                pending[i] = k
            if not trial:
                break
            allsubs = [s for _, _, subs in trial for s in subs]
            if used + len(allsubs) > budget:
                trial = trial[:max(1, len(trial) * (budget - used) // max(1, len(allsubs)))]
                allsubs = [s for _, _, subs in trial for s in subs]
            c.label(allsubs, f"r{r}k{trial[0][1]}")
            used += len(allsubs)
            for i, k, subs in trial:
                caught = any(not same(a, b) for a, b in zip(subs[:-1], subs[1:])) and all(s.get("labeled") for s in subs)
                log["tried"].append(dict(seg=i, k=k, caught=caught, labels=[(s["s"], s["e"], s.get("verb"), s.get("object")) for s in subs]))
                if caught:
                    accepted[i] = (k, subs)
                    pending.pop(i, None)
        # 반영: 채택된 구간은 작은 구간들로 교체(같은 라벨 이웃은 합침), 나머지는 단계만 기록
        new = []
        for sg in segs:
            i = sg["id"]
            if i in accepted:
                k, subs = accepted[i]
                for s in subs:
                    s.update(steps=k, origin=f"r{r}")
                    if new and new[-1].get("parent") == i and same(new[-1], s):
                        new[-1]["e"] = s["e"]
                    else:
                        new.append(s)
                log["split"].append(dict(seg=i, k=k, s=sg["s"], e=sg["e"], into=len(subs)))
            else:
                if i in pending or i in targets:
                    sg["steps"] = pending.get(i, sg["steps"])
                if i in merge_ids and new and new[-1]["id"] in merge_ids and same(new[-1], sg):
                    new[-1]["e"] = sg["e"]
                    log["merged"].append(i)
                else:
                    new.append(sg)
        segs = renumber([{k2: v2 for k2, v2 in s.items() if k2 != "parent"} | {"parent": None} for s in new])
        rounds.append(log)
        if not accepted and not log["merged"]:
            break  # 이번 회차에 바뀐 것이 없으면 맥락 분석을 다시 불러도 같은 답이다
        ctx = c.context(segs, f"r{r}")
    res = dict(clip=v, n=c.n, cfg=CFG, k0=k0, base=[s["s"] for s in base_segs[1:]], final=[s["s"] for s in segs[1:]],
               base_segments=base_segs, segments=segs, first_context=first_ctx, last_context=ctx, rounds=rounds,
               no_signal=no_signal, relabel_budget=budget, relabeled=used, calls=c.calls,
               luna_calls=len(c.calls), luna_wait_s=round(sum(x["elapsed_s"] for x in c.calls), 1),
               wall_s=round(time.monotonic() - t0, 1))
    (out / "result.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(v, f"n={c.n} 기본 {len(res['base'])}개 → 최종 {len(res['final'])}개, 문제 {len(first_ctx['problems'])}→{len(ctx['problems'])}, "
             f"호출 {len(c.calls)}, {res['wall_s']}s", flush=True)
    return res


# ---------- 채점 ----------

def match(p, r, tol=2.0):
    p, r = sorted(p), sorted(r)
    i = j = tp = 0
    while i < len(p) and j < len(r):
        if p[i] < r[j] - tol:
            i += 1
        elif r[j] < p[i] - tol:
            j += 1
        else:
            tp += 1; i += 1; j += 1
    return tp


def f1(tp, np_, nr):
    return 2 * tp / (np_ + nr) if np_ + nr else 0.0


def score():
    refs = json.loads((F5 / "runs/ref/reference_boundaries.json").read_text(encoding="utf-8"))["clips"]
    rows, agg = {}, {}
    for d in sorted((HERE / "runs" / RUN).glob("ai100-*/result.json")):
        R = json.loads(d.read_text(encoding="utf-8"))
        v, n = R["clip"], refs[R["clip"]]["n"]
        feats = np.load(EMB / f"{v}.npy").astype(np.float64)
        b = lambda xs: [x - 0.5 for x in xs]  # 경계 프레임 j → j-0.5초(f5 KTS와 같은 관례)
        preds = {"kts_base": b(R["base"]), "loop": b(R["final"]),
                 "kts_same_k": b(kts(feats, len(R["final"]), CFG["min_len"]))}  # 대조: 같은 개수를 전체 KTS로
        row = dict(n=n, problems_before=len(R["first_context"]["problems"]), problems_after=len(R["last_context"]["problems"]),
                   luna_calls=R["luna_calls"], wall_s=R["wall_s"], relabeled=R["relabeled"], no_signal=len(R["no_signal"]))
        for dd in ("2", "8"):
            ref = refs[v]["by_d"][dd]
            for name, p in preds.items():
                tp = match(p, ref)
                rng = random.Random(f"20261103|{v}|{dd}|{len(p)}")
                rnd = np.mean([match(sorted(rng.uniform(1, n - 1) for _ in p), ref) for _ in range(200)])
                row[f"{name}_d{dd}"] = dict(k=len(p), tp=tp, nref=len(ref), f1=round(f1(tp, len(p), len(ref)), 4),
                                            rand_f1=round(f1(rnd, len(p), len(ref)), 4))
                a = agg.setdefault(f"{name}_d{dd}", [0, 0, 0, 0.0])
                a[0] += tp; a[1] += len(p); a[2] += len(ref); a[3] += rnd
        rows[v] = row
    total = {k: dict(f1=round(f1(a[0], a[1], a[2]), 4), rand_f1=round(f1(a[3], a[1], a[2]), 4), k=a[1], nref=a[2]) for k, a in agg.items()}
    passed = dict(before=sum(r["problems_before"] == 0 for r in rows.values()), after=sum(r["problems_after"] == 0 for r in rows.values()),
                  clips=len(rows))
    out = dict(run=RUN, cfg=CFG, recipe_pass=passed, total=total, clips=rows,
               luna_calls=sum(r["luna_calls"] for r in rows.values()), minutes=round(sum(r["n"] for r in rows.values()) / 60, 1))
    (HERE / "runs" / RUN / "results.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(dict(recipe_pass=passed, total=total, luna_calls=out["luna_calls"], minutes=out["minutes"]), ensure_ascii=False, indent=1))


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "run":
        vids = sys.argv[2:] or CLIPS
        with ThreadPoolExecutor(int(os.environ.get("LOOP_WORKERS", "3"))) as pool:
            for _ in pool.map(run_clip, vids):
                pass
    elif cmd == "score":
        score()
