"""시간 문맥 창(전·후 비교) Gemini 라우팅 vs 1fps Gemini 기준선(기본·LOW 해상도).

  python run.py local    --split dev --run <id>              # 팬 검출·후보 신호 (API 없음)
  python run.py recall   --split dev --run <id>              # 후보가 투입 구간을 덮는 비율 (개발용 진단)
  python run.py overview --split dev --run <id> --env <.env> # 재료 목록 1회 호출
  python run.py windows  --split dev --run <id> --env <.env> # 후보 창 묶음 판독
  python run.py baseline --split dev --run <id> --env <.env> [--media default] [--fps 0.5]
  python run.py score    --split dev --run <id> [--baseline-run <id>]

채점 규칙(투입 이벤트 정의·일대일 매칭·재료 일치·3초 병합)은 이전 실험
20261021_five_stage_gemini_routing/run.py 의 함수를 그대로 불러 같은 기준으로 비교한다.
"""
import argparse
import base64
import csv
import hashlib
import importlib.util
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import cv2
import numpy as np
import yaml

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
CFG = yaml.safe_load((HERE / "config.yaml").read_text(encoding="utf-8"))
SPLIT = yaml.safe_load((HERE / "split.yaml").read_text(encoding="utf-8"))

_spec = importlib.util.spec_from_file_location("prev", HERE.parent / "20261021_five_stage_gemini_routing" / "run.py")
prev = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(prev)
assert prev.CFG["baseline"]["prompt"] == CFG["baseline"]["prompt"], "기준선 프롬프트가 이전 실험과 다름"

dump, load, sha256_file, decode, grab_full, jpeg, peaks = (
    prev.dump, prev.load, prev.sha256_file, prev.decode, prev.grab_full, prev.jpeg, prev.peaks)


def rows(split):
    with (ROOT / "Dataset/manifest.csv").open(encoding="utf-8", newline="") as f:
        m = {r["video_id"]: r for r in csv.DictReader(f)}
    return [m[v] for v in SPLIT[split]]


# ---------------------------------------------------------------- 로컬: 팬 ROI 변화 후보

def cmd_local(run_dir, split):
    from ultralytics import YOLOWorld
    p = CFG["pan"]
    model = YOLOWorld(p["yolo_weights"])
    model.set_classes(p["classes"])
    c = CFG["candidates"]
    for row in rows(split):
        vid = row["video_id"]
        out = run_dir / "videos" / vid / "local.json"
        if out.exists():
            continue
        t0 = time.time()
        times, frames, native, n = decode(ROOT / row["path"], CFG["analysis_fps"], CFG["work_long_side"])
        step = round(CFG["analysis_fps"] / p["detect_fps"])
        boxes = [None] * len(frames)
        for i in range(0, len(frames), step):
            r = model.predict(frames[i], conf=p["conf"], verbose=False)[0]
            if len(r.boxes):
                b = max(r.boxes, key=lambda b: float(b.conf))
                boxes[i] = [round(float(v), 1) for v in b.xyxy[0].tolist()]
        found = [i for i, b in enumerate(boxes) if b is not None]
        for i in range(len(boxes)):          # 가장 가까운 검출 프레임의 팬 박스를 쓴다
            if boxes[i] is None and found:
                boxes[i] = boxes[min(found, key=lambda j: abs(j - i))]
        h, w = frames[0].shape[:2]
        hists, motion = [], [0.0]
        prev_g = None
        for f, b in zip(frames, boxes):
            x1, y1, x2, y2 = [int(v) for v in (b or [0, 0, w, h])]
            roi = f[max(0, y1):y2, max(0, x1):x2]
            hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
            hh = cv2.calcHist([hsv], [0, 1], None, c["hist_bins"], [0, 180, 0, 256]).flatten()
            hists.append(hh / (hh.sum() + 1e-9))
            g = cv2.cvtColor(cv2.resize(roi, (96, 96)), cv2.COLOR_BGR2GRAY).astype(np.int16)
            if prev_g is not None:
                motion.append(float(np.abs(g - prev_g).mean()))
            prev_g = g
        hists = np.array(hists)
        a, b2 = c["before_after_s"]
        change = np.zeros(len(times))
        for i, t in enumerate(times):
            before = hists[(times >= t - b2) & (times <= t - a)]
            after = hists[(times >= t + a) & (times <= t + b2)]
            if len(before) and len(after):
                change[i] = cv2.compareHist(before.mean(0).astype(np.float32), after.mean(0).astype(np.float32),
                                            cv2.HISTCMP_BHATTACHARYYA)
        res = {"video_id": vid, "path": row["path"], "native_fps": native, "native_frames": n,
               "times_s": times.tolist(), "pan_boxes": boxes, "pan_detected_1fps": len(found),
               "detect_frames_1fps": len(range(0, len(frames), step)),
               "pan_hs_change": change.round(5).tolist(), "pan_motion": np.round(motion, 4).tolist(),
               "elapsed_s": round(time.time() - t0, 2)}
        dump(out, res)
        print(vid, "pan", len(found), "/", res["detect_frames_1fps"], res["elapsed_s"], "s")


def candidates(loc, signal=None, per_minute=None):
    c = CFG["candidates"]
    times = np.array(loc["times_s"])
    score = np.array(loc[signal or c["signal"]])
    if (signal or c["signal"]) == "pan_motion":     # 1s 평활
        k = CFG["analysis_fps"]
        score = np.convolve(score, np.ones(k) / k, mode="same")
    idx = peaks(score, times, c["min_distance_s"], 0.0)
    budget = max(1, round((per_minute or c["per_minute"]) * times[-1] / 60))
    idx = sorted(sorted(idx, key=lambda i: -score[i])[:budget])
    return [float(times[i]) for i in idx]


def cmd_recall(run_dir, split):
    """개발용 진단: 후보 시각이 투입 구간 [start-1, end+1]을 덮는 비율."""
    tol = prev.CFG["evaluation"]["event_tolerance_s"]
    for signal in ("pan_hs_change", "pan_motion"):
        for pm in (4, 6, 8, 12):
            cov = tot = nc = 0
            for row in rows(split):
                loc = load(run_dir / "videos" / row["video_id"] / "local.json")
                cs = candidates(loc, signal, pm)
                nc += len(cs)
                for g in prev.gt_events(prev.read_labels(row)):
                    tot += 1
                    cov += any(g["start_s"] - tol <= t <= g["end_s"] + tol for t in cs)
            print(f"{signal:14s} per_min={pm:2d} candidates={nc:3d} covered={cov}/{tot}")


# ---------------------------------------------------------------- Gemini

def api_key(path):
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if line.strip().startswith("GEMINI_API_KEY="):
            return line.split("=", 1)[1].strip().strip('"').strip("'")
    raise SystemExit("GEMINI_API_KEY 없음")


def gemini(key, parts, call_dir, media):
    g = CFG["gemini"]
    cfg = {"temperature": g["temperature"], "maxOutputTokens": g["max_output_tokens"],
           "thinkingConfig": {"thinkingLevel": g["thinking_level"].upper()}, "responseMimeType": "application/json"}
    if media:
        cfg["mediaResolution"] = media
    manifest = [p if "text" in p else {"image_sha256": hashlib.sha256(base64.b64decode(p["inlineData"]["data"])).hexdigest()}
                for p in parts]
    dump(call_dir / "request_manifest.json", {"model": g["model"], "thinking_level": g["thinking_level"],
                                              "generation_config": cfg, "parts": manifest})
    req = urllib.request.Request(
        f"https://generativelanguage.googleapis.com/v1beta/models/{g['model']}:generateContent",
        data=json.dumps({"contents": [{"role": "user", "parts": parts}], "generationConfig": cfg}).encode(),
        headers={"Content-Type": "application/json", "x-goog-api-key": key})
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            status, resp = r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        status, resp = e.code, {"error_body": e.read().decode("utf-8", "replace")[:2000]}
    except Exception as e:
        status, resp = None, {"error": repr(e)}
    text = None
    try:
        text = "".join(p.get("text", "") for p in resp["candidates"][0]["content"]["parts"] if not p.get("thought"))
    except Exception:
        pass
    receipt = {"requested_model": g["model"], "actual_model": resp.get("modelVersion"), "thinking_level": g["thinking_level"],
               "media_resolution": media or "default", "http_status": status, "elapsed_s": round(time.time() - t0, 2),
               "usage": resp.get("usageMetadata"),
               "finish_reason": (resp.get("candidates") or [{}])[0].get("finishReason"), "text": text}
    dump(call_dir / "response.json", resp)
    dump(call_dir / "receipt.json", receipt)
    return receipt


def img_part(img):
    return {"inlineData": {"mimeType": "image/jpeg",
                           "data": base64.b64encode(jpeg(img, CFG["gemini"]["image_long_side"])).decode()}}


def frames_at(video, ts):
    cap = cv2.VideoCapture(str(video))
    out = []
    for t in ts:
        cap.set(cv2.CAP_PROP_POS_MSEC, max(0.0, t) * 1000)
        ok, img = cap.read()
        out.append(img if ok else None)
    cap.release()
    return out


def parse_json(text):
    try:
        return json.loads(text)
    except Exception:
        return None


def items(j, key):
    """{"key": [...]} 또는 목록만 반환한 응답 모두 받는다 (dev 응답 확인 후 추가, 모든 조건에 동일 적용)."""
    if isinstance(j, dict):
        return j.get(key, [])
    if isinstance(j, list):
        return [x for x in j if isinstance(x, dict)]
    return []


def cmd_overview(run_dir, split, key):
    o = CFG["overview"]
    for row in rows(split):
        vid = row["video_id"]
        out = run_dir / "videos" / vid / "overview.json"
        if out.exists() and (load(out)["ingredients"] is not None):
            continue
        dur = float(row["duration_s"])
        ts = list(np.arange(0, dur, o["every_s"]))
        parts = []
        for t, img in zip(ts, frames_at(ROOT / row["path"], ts)):
            if img is not None:
                parts += [{"text": f"video_time_s={t:.1f}"}, img_part(img)]
        parts.append({"text": o["prompt"]})
        attempt = len(list((run_dir / "calls" / vid).glob("overview_a*"))) if (run_dir / "calls" / vid).exists() else 0
        rc = gemini(key, parts, run_dir / "calls" / vid / f"overview_a{attempt}", CFG["gemini"]["media_resolution"])
        ing = (parse_json(rc["text"]) or {}).get("ingredients")
        dump(out, {"video_id": vid, "frames": len(ts), "ingredients": ing, "receipt": rc})
        print(vid, rc["http_status"], ing)


def cmd_windows(run_dir, split, key):
    w = CFG["window"]
    for row in rows(split):
        vid = row["video_id"]
        out = run_dir / "videos" / vid / "windows.json"
        res = load(out) or {"video_id": vid, "candidates_s": None, "calls": []}
        loc = load(run_dir / "videos" / vid / "local.json")
        ov = load(run_dir / "videos" / vid / "overview.json")
        cands = candidates(loc)
        res["candidates_s"] = cands
        ingredients = ", ".join(ov["ingredients"] or []) or "unknown"
        prompt = CFG["window_prompt"].replace("{ingredients}", ingredients)
        groups = [list(range(i, min(i + w["windows_per_call"], len(cands)))) for i in range(0, len(cands), w["windows_per_call"])]
        done = {c["group"] for c in res["calls"] if c["receipt"]["http_status"] == 200 and parse_json(c["receipt"]["text"] or "")}
        for gi, grp in enumerate(groups):
            if gi in done:
                continue
            parts = []
            for k in grp:
                ts = [cands[k] + o for o in w["offsets_s"]]
                parts.append({"text": f"Window {k}:"})
                for t, img in zip(ts, frames_at(ROOT / row["path"], ts)):
                    if img is not None:
                        parts += [{"text": f"video_time_s={max(0.0, t):.1f}"}, img_part(img)]
            parts.append({"text": prompt})
            attempt = sum(c["group"] == gi for c in res["calls"])
            rc = gemini(key, parts, run_dir / "calls" / vid / f"windows_{gi:03d}_a{attempt}", CFG["gemini"]["media_resolution"])
            res["calls"].append({"group": gi, "attempt": attempt, "windows": grp, "receipt": rc})
            dump(out, res)
            print(vid, gi, rc["http_status"], (rc["text"] or "")[:150].replace("\n", " "))


def baseline_tag(media, fps):
    tag = "baseline_default" if media == "default" else "baseline_low"
    return tag if float(fps) == 1.0 else f"{tag}_fps{fps:g}"


def cmd_baseline(run_dir, split, key, media, fps):
    b = CFG["baseline"]
    tag = baseline_tag(media, fps)
    media = None if media == "default" else CFG["gemini"]["media_resolution"]
    for row in rows(split):
        vid = row["video_id"]
        out = run_dir / tag / vid / "baseline.json"
        res = load(out, {"video_id": vid, "media_resolution": media or "default", "calls": []})
        times, frames, _, _ = decode(ROOT / row["path"], fps, b["long_side"])
        chunks = [list(range(i, min(i + b["frames_per_call"], len(times)))) for i in range(0, len(times), b["frames_per_call"])]
        done = {c["chunk"] for c in res["calls"] if c["receipt"]["http_status"] == 200 and parse_json(c["receipt"]["text"] or "")}
        for ci, chunk in enumerate(chunks):
            if ci in done:
                continue
            parts = []
            for i in chunk:
                parts += [{"text": f"video_time_s={times[i]:.1f}"},
                          {"inlineData": {"mimeType": "image/jpeg", "data": base64.b64encode(jpeg(frames[i])).decode()}}]
            parts.append({"text": b["prompt"]})
            attempt = sum(c["chunk"] == ci for c in res["calls"])
            rc = gemini(key, parts, run_dir / "calls" / vid / f"{tag}_{ci:03d}_a{attempt}", media)
            res["calls"].append({"chunk": ci, "attempt": attempt, "times_s": [float(times[i]) for i in chunk], "receipt": rc})
            dump(out, res)
            print(tag, vid, ci, rc["http_status"], (rc["text"] or "")[:100].replace("\n", " "))


# ---------------------------------------------------------------- 채점

BASELINE_TAGS = ("baseline_default", "baseline_low", "baseline_low_fps0.5", "baseline_low_fps0.25")

def baseline_preds(base):
    final = {}
    for c in base["calls"]:
        final[c["chunk"]] = c
    preds, invalid = [], 0
    for c in final.values():
        j = parse_json(c["receipt"]["text"] or "")
        if j is None:
            invalid += 1
            continue
        for e in items(j, "events"):
            preds.append({"time_s": float(e["time_s"]), "ingredient": e.get("ingredient")})
    return preds, invalid


def method_summary(per_video, key):
    vs = [v[key] for v in per_video if key in v]
    if not vs:
        return None
    gt = sum(v["event_eval"]["gt"] for v in vs)
    pred = sum(v["event_eval"]["pred"] for v in vs)
    m = sum(v["event_eval"]["matched"] for v in vs)
    ok = sum(v["event_eval"]["ingredient_correct"] for v in vs)
    return {"videos": len(vs), "gt_events": gt, "pred_events": pred, "matched": m, "ingredient_correct": ok,
            "event_recall": round(m / gt, 4) if gt else None, "event_precision": round(m / pred, 4) if pred else None,
            "end_to_end_recall": round(ok / gt, 4) if gt else None,
            "total_tokens": sum(v["usage"]["totalTokenCount"] for v in vs),
            "prompt_tokens": sum(v["usage"]["promptTokenCount"] for v in vs),
            "thought_tokens": sum(v["usage"]["thoughtsTokenCount"] for v in vs),
            "calls": sum(v["usage"]["calls"] for v in vs),
            "calls_without_usage": sum(v["usage"]["calls_without_usage"] for v in vs),
            "images": sum(v.get("images", 0) for v in vs)}


def cmd_score(run_dir, split, base_dir):
    result = {"run_id": run_dir.name, "split": split, "config_sha256": sha256_file(HERE / "config.yaml"),
              "split_sha256": sha256_file(HERE / "split.yaml"), "run_py_sha256": sha256_file(HERE / "run.py"),
              "scoring_module_sha256": sha256_file(Path(_spec.origin)), "videos": []}
    for row in rows(split):
        vid = row["video_id"]
        gts = prev.gt_events(prev.read_labels(row))
        v = {"video_id": vid, "dish": row["dish"], "annotation_path": row["annotation_path"],
             "annotation_sha256": sha256_file(ROOT / row["annotation_path"]), "gt_adding_events": gts}
        win = load(run_dir / "videos" / vid / "windows.json")
        ov = load(run_dir / "videos" / vid / "overview.json")
        if win and ov:
            final = {}
            for c in win["calls"]:
                final[c["group"]] = c
            preds, invalid, answers = [], 0, {}
            for c in final.values():
                j = parse_json(c["receipt"]["text"] or "")
                if j is None:
                    invalid += 1
                    continue
                for x in items(j, "windows"):
                    answers[int(x["window"])] = x.get("added")
            for k, t in enumerate(win["candidates_s"]):
                a = answers.get(k)
                ing = None if a is None or str(a).strip().lower() in ("none", "nothing", "") else str(a)
                if ing:
                    preds.append({"time_s": t, "ingredient": ing})
            receipts = [ov["receipt"]] + [c["receipt"] for c in win["calls"]]
            v["window_method"] = {"candidates": len(win["candidates_s"]), "invalid_final_calls": invalid,
                                  "missing_window_answers": sum(1 for k in range(len(win["candidates_s"])) if k not in answers),
                                  "overview_ingredients": ov["ingredients"],
                                  "images": ov["frames"] + len(win["candidates_s"]) * len(CFG["window"]["offsets_s"]),
                                  "event_eval": prev.match_events(prev.merge_preds(preds), gts),
                                  "usage": prev.usage_sum(receipts)}
        for tag in BASELINE_TAGS:
            base = load(base_dir / tag / vid / "baseline.json")
            if base is None and tag == "baseline_default" and split == "dev":
                base = load(HERE.parent / "20261021_five_stage_gemini_routing/runs/20261021_v1/baseline" / vid / "baseline.json")
                if base:
                    v["baseline_default_source"] = "20261021_five_stage_gemini_routing/runs/20261021_v1"
            if base:
                preds, invalid = baseline_preds(base)
                v[tag] = {"invalid_final_calls": invalid, "images": sum(len(c["times_s"]) for c in {c["chunk"]: c for c in base["calls"]}.values()),
                          "event_eval": prev.match_events(prev.merge_preds(preds), gts),
                          "usage": prev.usage_sum([c["receipt"] for c in base["calls"]])}
        result["videos"].append(v)
    result["summary"] = {k: method_summary(result["videos"], k) for k in ("window_method",) + BASELINE_TAGS}
    d = result["summary"].get("baseline_default")
    for k in ("window_method",) + BASELINE_TAGS[1:]:
        s = result["summary"].get(k)
        if s and d and d["total_tokens"]:
            s["token_reduction_vs_default_baseline"] = round(1 - s["total_tokens"] / d["total_tokens"], 4)
    dump(run_dir / "result.json", result)
    print(json.dumps(result["summary"], ensure_ascii=False, indent=2))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["local", "recall", "overview", "windows", "baseline", "score"])
    ap.add_argument("--split", choices=["dev", "heldout"], required=True)
    ap.add_argument("--run", required=True)
    ap.add_argument("--env")
    ap.add_argument("--media", choices=["low", "default"], default="low")
    ap.add_argument("--fps", type=float, default=1.0, help="baseline 샘플링 fps")
    ap.add_argument("--baseline-run")
    a = ap.parse_args()
    run_dir = HERE / "runs" / a.run
    run_dir.mkdir(parents=True, exist_ok=True)
    if a.command == "local":
        cmd_local(run_dir, a.split)
    elif a.command == "recall":
        cmd_recall(run_dir, a.split)
    elif a.command == "score":
        cmd_score(run_dir, a.split, HERE / "runs" / (a.baseline_run or a.run))
    else:
        key = api_key(a.env)
        if a.command == "overview":
            cmd_overview(run_dir, a.split, key)
        elif a.command == "windows":
            cmd_windows(run_dir, a.split, key)
        else:
            cmd_baseline(run_dir, a.split, key, a.media, a.fps)


if __name__ == "__main__":
    sys.exit(main())
