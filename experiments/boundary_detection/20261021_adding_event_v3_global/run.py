"""재료 투입 v3: 전역 문맥 단일 호출 관점과 '있음/없음' 확인 단계.

  python run.py global   --split dev --run <id> --method g05 --env <.env>   # 영상 전체 프레임을 한 호출에
  python run.py chunks   --split holdout --run <id> --method a05_low --env <.env>  # 12장 묶음 (toward90과 같은 방식)
  python run.py ensemble --split dev --run <id> --method ens_a05_g05 --env <.env>
  python run.py score    --split dev --run <id>

Gemini 호출·클립 생성·채점 함수는 ../20261021_adding_event_toward90 의 run.py, evaluate.py(평가 v2)를 그대로 쓴다.
dev의 a05_low·b1_default는 toward90 실행의 응답을 재사용한다(같은 프롬프트·설정).
"""
import argparse
import importlib.util
import json
import os
import sys
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
T90 = HERE.parent / "20261021_adding_event_toward90"
sys.path.insert(0, str(T90))
import evaluate as E  # noqa: E402  평가 v2

_spec = importlib.util.spec_from_file_location("t90run", T90 / "run.py")
t90 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(t90)

ROOT = t90.ROOT
CFG = yaml.safe_load((HERE / "config.yaml").read_text(encoding="utf-8"))
SPLIT = yaml.safe_load((HERE / "split.yaml").read_text(encoding="utf-8"))
dump, load, sha256_file, parse_json, items, labels = t90.dump, t90.load, t90.sha256_file, t90.parse_json, t90.items, t90.labels
assert t90.CFG["gemini"] == CFG["gemini"], "Gemini 설정이 toward90과 다름"


def rows(split):
    import csv
    with (ROOT / "Dataset/manifest.csv").open(encoding="utf-8", newline="") as f:
        m = {r["video_id"]: r for r in csv.DictReader(f)}
    return [m[v] for v in SPLIT[split]]


def reused_dir(method, vid):
    """dev에서 toward90 응답을 재사용할 경로. 없으면 None."""
    for run in ("dev_iter", "test_v1"):
        p = T90 / "runs" / run / method / vid / "result.json"
        if p.exists():
            return p
    if method == "b1_default":
        src = t90.prior_sources(vid).get("baseline_default")
        return src
    return None


def events_of(run_dir, method, vid):
    """(예측, 토큰, 호출 수). 현재 실행에 없으면 재사용 경로에서 읽는다."""
    p = run_dir / method / vid / "result.json"
    if not p.exists():
        p = reused_dir(method, vid)
        if p is None:
            return None, 0, 0
        if p.name == "baseline.json":
            preds, tok, calls = t90.baseline_events(p)
            return preds, tok, calls
    res = load(p)
    preds = res.get("final_events")
    if preds is None:
        ok = [c for c in res["calls"] if parse_json(c["receipt"]["text"] or "") is not None]
        preds = []
        if ok:
            for e in items(parse_json(ok[-1]["receipt"]["text"]), "events"):
                try:
                    preds.append({"time_s": float(e["time_s"]), "ingredient": e.get("ingredient")})
                except Exception:
                    pass
    tok = sum((c["receipt"].get("usage") or {}).get("totalTokenCount", 0) for c in res["calls"])
    return preds, tok, len(res["calls"])


# ---------------------------------------------------------------- 전역 단일 호출

def cmd_global(run_dir, split, key, method):
    m = CFG["methods"][method]
    for row in rows(split):
        vid = row["video_id"]
        out = run_dir / method / vid / "result.json"
        res = load(out, {"video_id": vid, "method": method, "calls": []})
        if any(parse_json(c["receipt"]["text"] or "") is not None and c["receipt"]["http_status"] == 200 for c in res["calls"]):
            continue
        times, imgs = t90.sample_frames(ROOT / row["path"], m["fps"], m["long_side"])
        parts = []
        for t, b in zip(times, imgs):
            parts += [{"text": f"video_time_s={t:.1f}"}, {"inlineData": {"mimeType": "image/jpeg", "data": b}}]
        dur = float(row["duration_s"])
        parts.append({"text": CFG["prompts"][m["prompt"]].replace("{step}", f"{1 / m['fps']:g}").replace("{duration}", f"{dur:.0f}")})
        attempt = len(res["calls"])
        rc = t90.gemini(key, parts, run_dir / "calls" / method / vid / f"a{attempt}", m.get("media_resolution"))
        res["calls"].append({"attempt": attempt, "frames": len(times), "receipt": rc})
        ev = []
        for e in items(parse_json(rc["text"] or ""), "events"):
            try:
                ev.append({"time_s": float(e["time_s"]), "ingredient": e.get("ingredient")})
            except Exception:
                pass
        res["final_events"] = ev
        dump(out, res)
        print(method, vid, rc["http_status"], rc["finish_reason"], (rc.get("usage") or {}).get("totalTokenCount"), len(ev))


def sample_offset(video, fps, long_side, offset_s):
    """offset_s부터 1/fps 간격으로 프레임을 뽑는다 (예: 0.5fps, offset 1s → 1, 3, 5초)."""
    import cv2
    cap = cv2.VideoCapture(str(video))
    native = cap.get(cv2.CAP_PROP_FPS)
    times, imgs, idx, next_t = [], [], 0, offset_s
    while cap.grab():
        t = idx / native
        if t + 1e-6 >= next_t:
            ok, img = cap.retrieve()
            if ok:
                times.append(round(t, 3))
                imgs.append(t90.jpeg_b64(img, long_side))
            next_t += 1.0 / fps
        idx += 1
    cap.release()
    return times, imgs


def cmd_chunks(run_dir, split, key, method):
    """toward90 frames 방식(12장 묶음)과 같고, offset_s만 추가로 받는다."""
    m = CFG["methods"][method]
    for row in rows(split):
        vid = row["video_id"]
        out = run_dir / method / vid / "result.json"
        res = load(out, {"video_id": vid, "method": method, "calls": []})
        times, imgs = sample_offset(ROOT / row["path"], m["fps"], m["long_side"], m.get("offset_s", 0.0))
        chunks = [list(range(i, min(i + m["frames_per_call"], len(times)))) for i in range(0, len(times), m["frames_per_call"])]
        done = {c["chunk"] for c in res["calls"] if c["receipt"]["http_status"] == 200 and parse_json(c["receipt"]["text"] or "") is not None}
        for ci, ch in enumerate(chunks):
            if ci in done:
                continue
            parts = []
            for i in ch:
                parts += [{"text": f"video_time_s={times[i]:.1f}"}, {"inlineData": {"mimeType": "image/jpeg", "data": imgs[i]}}]
            parts.append({"text": CFG["prompts"][m["prompt"]]})
            attempt = sum(c["chunk"] == ci for c in res["calls"])
            rc = t90.gemini(key, parts, run_dir / "calls" / method / vid / f"chunk{ci:03d}_a{attempt}", m.get("media_resolution"))
            res["calls"].append({"chunk": ci, "attempt": attempt, "times_s": [times[i] for i in ch], "receipt": rc})
            dump(out, res)
            print(method, vid, ci, rc["http_status"], rc["finish_reason"])
        final = {c["chunk"]: c for c in res["calls"]}
        ev = []
        for c in final.values():
            for e in items(parse_json(c["receipt"]["text"] or ""), "events"):
                try:
                    ev.append({"time_s": float(e["time_s"]), "ingredient": e.get("ingredient")})
                except Exception:
                    pass
        res["final_events"] = ev
        dump(out, res)


# ---------------------------------------------------------------- 두 관점 + 있음/없음 확인

def cmd_ensemble(run_dir, split, key, method):
    m = CFG["methods"][method]
    cache = Path(os.environ["TOWARD90_CACHE"])
    for row in rows(split):
        vid = row["video_id"]
        dur = float(row["duration_s"])
        out = run_dir / method / vid / "result.json"
        res = load(out, {"video_id": vid, "method": method, "views": m["views"], "calls": [], "checks": {}})
        views = []
        for v in m["views"]:
            pr = events_of(run_dir, v, vid)[0] or []
            views.append(E.merge_preds([p for p in pr if p.get("ingredient") and 0 <= p["time_s"] <= dur]))
        a, b = views
        tol = m["agree_tol_s"]
        a_ok = [any(abs(x["time_s"] - y["time_s"]) <= tol for y in b) for x in a]
        b_ok = [any(abs(x["time_s"] - y["time_s"]) <= tol for y in a) for x in b]
        agreed = [dict(x, route="agreed") for x, g in zip(a, a_ok) if g]
        single = sorted([dict(x, view=m["views"][0]) for x, g in zip(a, a_ok) if not g] +
                        [dict(x, view=m["views"][1]) for x, g in zip(b, b_ok) if not g], key=lambda x: x["time_s"])
        res["agreed"], res["singletons"] = agreed, single
        for k, p in enumerate(single):
            c = res["checks"].get(str(k))
            if c and c["answer"] is not None:
                continue
            lo, hi = max(0.0, p["time_s"] - m["half_window_s"]), min(dur, p["time_s"] + m["half_window_s"])
            clip = t90.make_clip(ROOT / row["path"], cache / f"{vid}_c_{lo:.1f}_{hi:.1f}_{m['fps']}_{m['long_side']}.mp4",
                                 m["fps"], m["long_side"], lo, hi)
            prompt = CFG["prompts"][m["prompt"]].replace("{a}", f"{lo:.1f}").replace("{b}", f"{hi:.1f}")
            attempt = sum(1 for x in res["calls"] if x["check"] == k)
            rc = t90.gemini(key, [t90.video_part(clip, m["fps"]), {"text": prompt}],
                            run_dir / "calls" / method / vid / f"check{k:03d}_a{attempt}", m.get("media_resolution"))
            res["calls"].append({"check": k, "attempt": attempt, "receipt": rc})
            res["checks"][str(k)] = {"singleton": p, "answer": parse_json(rc["text"] or "")}
            dump(out, res)
            print(method, vid, k, p["time_s"], p["ingredient"], p["view"], "->", (rc["text"] or "")[:60].replace("\n", " "))
        kept = []
        for k, p in enumerate(single):
            ans = (res["checks"].get(str(k)) or {}).get("answer")
            if isinstance(ans, dict) and ans.get("added") is True:
                kept.append(dict(p, route="verified"))
        res["final_events"] = agreed + kept
        dump(out, res)


# ---------------------------------------------------------------- 채점

def cmd_score(run_dir, split):
    out = {"run": run_dir.name, "split": split, "evaluator_sha256": sha256_file(T90 / "evaluate.py"),
           "config_sha256": sha256_file(HERE / "config.yaml"), "run_py_sha256": sha256_file(HERE / "run.py"),
           "split_sha256": sha256_file(HERE / "split.yaml"), "t90_run_py_sha256": sha256_file(T90 / "run.py"), "methods": {}}
    for method, m in CFG["methods"].items():
        vids, tok_sum, call_sum, reused = [], 0, 0, 0
        for row in rows(split):
            vid = row["video_id"]
            preds, tok, calls = events_of(run_dir, method, vid)
            if preds is None:
                continue
            if not (run_dir / method / vid / "result.json").exists():
                reused += 1
            for v in m.get("views", []):
                _, t2, c2 = events_of(run_dir, v, vid)
                tok, calls = tok + t2, calls + c2
            tok_sum += tok
            call_sum += calls
            ev = E.evaluate(preds, E.gt_events(labels(row)))
            vids.append({"video_id": vid, "dish": row["dish"], "annotation_sha256": sha256_file(ROOT / row["annotation_path"]),
                         "tokens": tok, **ev})
        if not vids:
            continue
        s = E.summarize(vids) | {"videos": len(vids), "videos_reused_from_toward90": reused,
                                 "tokens_incl_views": tok_sum, "calls_incl_views": call_sum}
        out["methods"][method] = {"summary": s, "videos": vids}
        print(f"{method:14s}", json.dumps({k: s[k] for k in ("videos", "gt_events", "pred_events", "time_recall", "recall_category",
                                                            "recall_strict", "precision_outside_lower_bound", "tokens_incl_views")}))
    dump(run_dir / "result.json", out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["global", "chunks", "ensemble", "score"])
    ap.add_argument("--split", choices=["dev", "holdout"], required=True)
    ap.add_argument("--run", required=True)
    ap.add_argument("--method")
    ap.add_argument("--env")
    a = ap.parse_args()
    run_dir = HERE / "runs" / a.run
    if a.command == "score":
        return cmd_score(run_dir, a.split)
    key = t90.api_key(a.env)
    {"global": cmd_global, "chunks": cmd_chunks, "ensemble": cmd_ensemble}[a.command](run_dir, a.split, key, a.method)


if __name__ == "__main__":
    sys.exit(main())
