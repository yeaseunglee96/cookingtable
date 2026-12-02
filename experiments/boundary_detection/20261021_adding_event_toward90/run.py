"""재료 투입 시점·종류 90% 목표 반복 실험.

  python run.py rescore  --split dev                      # 이전 두 실험 출력을 평가 v2로 재채점 (API 없음)
  python run.py video    --split dev --run <id> --method <이름> --env <.env>
  python run.py verify   --split dev --run <id> --method <이름> --from <방법> --env <.env>
  python run.py score    --split dev --run <id>

방법 정의는 config.yaml의 methods 아래에 있다. 채점은 evaluate.py(평가 v2)를 쓴다.
"""
import argparse
import base64
import csv
import hashlib
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import cv2
import numpy as np
import yaml

import evaluate as E

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
CFG = yaml.safe_load((HERE / "config.yaml").read_text(encoding="utf-8"))
SPLIT = yaml.safe_load((HERE / "split.yaml").read_text(encoding="utf-8"))
PREV_FIVE = HERE.parent / "20261021_five_stage_gemini_routing"
PREV_TWR = HERE.parent / "20261021_temporal_window_routing"


def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def dump(p, o):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(o, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def load(p, d=None):
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else d


def rows(split):
    with (ROOT / "Dataset/manifest.csv").open(encoding="utf-8", newline="") as f:
        m = {r["video_id"]: r for r in csv.DictReader(f)}
    return [m[v] for v in SPLIT[split]]


def labels(row):
    with (ROOT / row["annotation_path"]).open(encoding="utf-8-sig", newline="") as f:
        return [(float(r["start_s"]), float(r["end_s"]), r["label"]) for r in csv.DictReader(f)]


def parse_json(text):
    try:
        return json.loads(text)
    except Exception:
        return None


def items(j, key):
    if isinstance(j, dict):
        return j.get(key, [])
    if isinstance(j, list):
        return [x for x in j if isinstance(x, dict)]
    return []


# ---------------------------------------------------------------- 이전 출력 재채점

def prior_sources(vid):
    """조건 이름 → 이전 실험의 baseline.json 경로 후보."""
    out = {}
    for tag in ("baseline_default", "baseline_low", "baseline_low_fps0.5", "baseline_low_fps0.25"):
        for run in ("dev_v1", "heldout_v1"):
            p = PREV_TWR / "runs" / run / tag / vid / "baseline.json"
            if p.exists():
                out[tag] = p
    if "baseline_default" not in out:
        p = PREV_FIVE / "runs/20261021_v1/baseline" / vid / "baseline.json"
        if p.exists():
            out["baseline_default"] = p
    return out


def baseline_events(path):
    b = load(path)
    final = {c["chunk"]: c for c in b["calls"]}
    preds = []
    for c in final.values():
        for e in items(parse_json(c["receipt"]["text"] or ""), "events"):
            try:
                preds.append({"time_s": float(e["time_s"]), "ingredient": e.get("ingredient")})
            except Exception:
                pass
    usage = [c["receipt"].get("usage") or {} for c in b["calls"]]
    return preds, sum(u.get("totalTokenCount", 0) for u in usage), len(b["calls"])


def cmd_rescore(split):
    res = {"split": split, "evaluator_sha256": sha256_file(HERE / "evaluate.py"), "conditions": {}}
    for row in rows(split):
        gts = E.gt_events(labels(row))
        for tag, p in prior_sources(row["video_id"]).items():
            preds, tok, calls = baseline_events(p)
            c = res["conditions"].setdefault(tag, {"videos": [], "tokens": 0, "calls": 0})
            ev = E.evaluate(preds, gts)
            c["videos"].append({"video_id": row["video_id"], "dish": row["dish"], "source": str(p.relative_to(ROOT)), **ev})
            c["tokens"] += tok
            c["calls"] += calls
    for tag, c in res["conditions"].items():
        c["summary"] = E.summarize(c["videos"]) | {"tokens": c["tokens"], "calls": c["calls"], "videos": len(c["videos"])}
        print(f"{tag:22s}", json.dumps({k: c['summary'][k] for k in ('videos', 'gt_events', 'time_recall', 'recall_category', 'recall_strict', 'precision_outside_lower_bound', 'tokens')}))
    dump(HERE / "runs" / f"rescore_prior_{split}" / "result.json", res)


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
    manifest = []
    for p in parts:
        if "inlineData" in p:
            raw = base64.b64decode(p["inlineData"]["data"])
            manifest.append({"mime": p["inlineData"]["mimeType"], "sha256": hashlib.sha256(raw).hexdigest(),
                             "bytes": len(raw), "videoMetadata": p.get("videoMetadata")})
        else:
            manifest.append(p)
    dump(call_dir / "request_manifest.json", {"model": g["model"], "thinking_level": g["thinking_level"],
                                              "generation_config": cfg, "parts": manifest})
    req = urllib.request.Request(
        f"https://generativelanguage.googleapis.com/v1beta/models/{g['model']}:generateContent",
        data=json.dumps({"contents": [{"role": "user", "parts": parts}], "generationConfig": cfg}).encode(),
        headers={"Content-Type": "application/json", "x-goog-api-key": key})
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=600) as r:
            status, resp = r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        status, resp = e.code, {"error_body": e.read().decode("utf-8", "replace")[:3000]}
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


# ---------------------------------------------------------------- 동영상 변환 (타임스탬프 각인)

def ffmpeg_exe():
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def make_clip(video, out, fps, long_side, start_s=0.0, end_s=None, stamp=True):
    """원본에서 fps로 프레임을 뽑아 긴 변 long_side로 줄이고 좌상단에 원본 기준 시각을 새겨 H.264 mp4로 쓴다."""
    if out.exists():
        return out
    out.parent.mkdir(parents=True, exist_ok=True)
    cap = cv2.VideoCapture(str(video))
    native = cap.get(cv2.CAP_PROP_FPS)
    total = cap.get(cv2.CAP_PROP_FRAME_COUNT) / native
    end_s = min(end_s if end_s is not None else total, total)
    w0, h0 = cap.get(cv2.CAP_PROP_FRAME_WIDTH), cap.get(cv2.CAP_PROP_FRAME_HEIGHT)
    s = long_side / max(w0, h0)
    w, h = int(round(w0 * s / 2) * 2), int(round(h0 * s / 2) * 2)
    proc = subprocess.Popen([ffmpeg_exe(), "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr24",
                             "-s", f"{w}x{h}", "-r", str(fps), "-i", "-", "-an", "-c:v", "libx264", "-preset", "veryfast",
                             "-crf", str(CFG["video"]["crf"]), "-pix_fmt", "yuv420p", str(out)], stdin=subprocess.PIPE)
    t = start_s
    idx = int(start_s * native)
    cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
    while t < end_s - 1e-6:
        target = int(round(t * native))
        while idx < target:
            cap.grab()
            idx += 1
        ok, img = cap.read()
        idx += 1
        if not ok:
            break
        img = cv2.resize(img, (w, h), interpolation=cv2.INTER_AREA)
        if stamp:
            txt = f"t={t:.1f}s"
            scale = max(0.6, h / 360 * 0.8)
            cv2.rectangle(img, (0, 0), (int(170 * scale), int(36 * scale)), (0, 0, 0), -1)
            cv2.putText(img, txt, (int(6 * scale), int(27 * scale)), cv2.FONT_HERSHEY_SIMPLEX, scale, (255, 255, 255),
                        max(1, int(2 * scale)), cv2.LINE_AA)
        proc.stdin.write(img.tobytes())
        t += 1.0 / fps
    cap.release()
    proc.stdin.close()
    proc.wait()
    return out


def video_part(path, fps):
    data = base64.b64encode(path.read_bytes()).decode()
    return {"inlineData": {"mimeType": "video/mp4", "data": data}, "videoMetadata": {"fps": fps}}


# ---------------------------------------------------------------- 방법: 동영상 전체 1회 판독

def cmd_video(run_dir, split, key, method):
    m = CFG["methods"][method]
    cache = Path(os.environ["TOWARD90_CACHE"])  # 변환 mp4는 저장소 밖에 둔다
    for row in rows(split):
        vid = row["video_id"]
        out = run_dir / method / vid / "result.json"
        res = load(out, {"video_id": vid, "method": method, "calls": []})
        if any(c["receipt"]["http_status"] == 200 and parse_json(c["receipt"]["text"] or "") is not None for c in res["calls"]):
            continue
        clip = make_clip(ROOT / row["path"], cache / f"{vid}_{m['fps']}fps_{m['long_side']}_{'stamp' if m.get('stamp', True) else 'plain'}.mp4",
                         m["fps"], m["long_side"], stamp=m.get("stamp", True))
        dur = float(row["duration_s"])
        parts = [video_part(clip, m["fps"]), {"text": CFG["prompts"][m["prompt"]].replace("{duration}", f"{dur:.0f}")}]
        attempt = len(res["calls"])
        rc = gemini(key, parts, run_dir / "calls" / method / vid / f"a{attempt}", m.get("media_resolution"))
        res["calls"].append({"attempt": attempt, "clip_sha256": sha256_file(clip), "clip_bytes": clip.stat().st_size,
                             "receipt": rc})
        dump(out, res)
        print(method, vid, rc["http_status"], rc["finish_reason"], (rc.get("usage") or {}).get("totalTokenCount"),
              (rc["text"] or "")[:120].replace("\n", " "))


def method_events(run_dir, method, vid):
    res = load(run_dir / method / vid / "result.json")
    if not res:
        return None, 0, 0
    ok = [c for c in res["calls"] if parse_json(c["receipt"]["text"] or "") is not None]
    preds = []
    if res.get("final_events") is not None:
        preds = res["final_events"]
    elif ok:
        for e in items(parse_json(ok[-1]["receipt"]["text"]), "events"):
            try:
                preds.append({"time_s": float(e["time_s"]), "ingredient": e.get("ingredient")})
            except Exception:
                pass
    tok = sum((c["receipt"].get("usage") or {}).get("totalTokenCount", 0) for c in res["calls"])
    return preds, tok, len(res["calls"])


# ---------------------------------------------------------------- 방법: 균등 프레임 이미지 (관점 A)

def jpeg_b64(img, long_side):
    h, w = img.shape[:2]
    s = min(1.0, long_side / max(h, w))
    img = cv2.resize(img, (round(w * s), round(h * s)), interpolation=cv2.INTER_AREA)
    return base64.b64encode(cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 90])[1].tobytes()).decode()


def sample_frames(video, fps, long_side):
    cap = cv2.VideoCapture(str(video))
    native = cap.get(cv2.CAP_PROP_FPS)
    times, imgs, idx, next_t = [], [], 0, 0.0
    while cap.grab():
        t = idx / native
        if t + 1e-6 >= next_t:
            ok, img = cap.retrieve()
            if ok:
                times.append(round(t, 3))
                imgs.append(jpeg_b64(img, long_side))
            next_t += 1.0 / fps
        idx += 1
    cap.release()
    return times, imgs


def cmd_frames(run_dir, split, key, method):
    m = CFG["methods"][method]
    for row in rows(split):
        vid = row["video_id"]
        out = run_dir / method / vid / "result.json"
        res = load(out, {"video_id": vid, "method": method, "calls": []})
        times, imgs = sample_frames(ROOT / row["path"], m["fps"], m["long_side"])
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
            rc = gemini(key, parts, run_dir / "calls" / method / vid / f"chunk{ci:03d}_a{attempt}", m.get("media_resolution"))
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


# ---------------------------------------------------------------- 방법: 두 관점 일치 + 단독 이벤트만 확인

def cmd_ensemble(run_dir, split, key, method):
    m = CFG["methods"][method]
    cache = Path(os.environ["TOWARD90_CACHE"])
    for row in rows(split):
        vid = row["video_id"]
        out = run_dir / method / vid / "result.json"
        res = load(out, {"video_id": vid, "method": method, "views": m["views"], "calls": [], "checks": {}})
        a = E.merge_preds([p for p in (method_events(run_dir, m["views"][0], vid)[0] or []) if p.get("ingredient")])
        b = E.merge_preds([p for p in (method_events(run_dir, m["views"][1], vid)[0] or []) if p.get("ingredient")])
        tol = m["agree_tol_s"]
        a_ok = [any(abs(x["time_s"] - y["time_s"]) <= tol for y in b) for x in a]
        b_ok = [any(abs(x["time_s"] - y["time_s"]) <= tol for y in a) for x in b]
        agreed = [dict(x, route="agreed") for x, g in zip(a, a_ok) if g]
        single = [dict(x, view=m["views"][0]) for x, g in zip(a, a_ok) if not g] +                  [dict(x, view=m["views"][1]) for x, g in zip(b, b_ok) if not g]
        single.sort(key=lambda x: x["time_s"])
        res["agreed"], res["singletons"] = agreed, single
        dur = float(row["duration_s"])
        for k, p in enumerate(single):
            if str(k) in res["checks"] and res["checks"][str(k)]["answer"] is not None:
                continue
            lo, hi = max(0.0, p["time_s"] - m["half_window_s"]), min(dur, p["time_s"] + m["half_window_s"])
            clip = make_clip(ROOT / row["path"], cache / f"{vid}_c_{lo:.1f}_{hi:.1f}_{m['fps']}_{m['long_side']}.mp4",
                             m["fps"], m["long_side"], lo, hi)
            prompt = CFG["prompts"][m["prompt"]].replace("{a}", f"{lo:.1f}").replace("{b}", f"{hi:.1f}")
            attempt = sum(c["check"] == k for c in res["calls"])
            rc = gemini(key, [video_part(clip, m["fps"]), {"text": prompt}],
                        run_dir / "calls" / method / vid / f"check{k:03d}_a{attempt}", m.get("media_resolution"))
            res["calls"].append({"check": k, "attempt": attempt, "receipt": rc})
            res["checks"][str(k)] = {"singleton": p, "answer": parse_json(rc["text"] or "")}
            dump(out, res)
            print(method, vid, k, p["time_s"], p["ingredient"], p["view"], "->", (rc["text"] or "")[:90].replace("\n", " "))
        verified = []
        for c in res["checks"].values():
            for e in items(c["answer"], "events"):
                try:
                    verified.append({"time_s": float(e["time_s"]), "ingredient": e.get("ingredient"), "route": "verified"})
                except Exception:
                    pass
        res["final_events"] = agreed + verified
        dump(out, res)


# ---------------------------------------------------------------- 방법: 2단계 확인

def cmd_verify(run_dir, split, key, method, source):
    m = CFG["methods"][method]
    cache = Path(os.environ["TOWARD90_CACHE"])  # 변환 mp4는 저장소 밖에 둔다
    for row in rows(split):
        vid = row["video_id"]
        out = run_dir / method / vid / "result.json"
        res = load(out, {"video_id": vid, "method": method, "source": source, "calls": [], "checks": {}})
        preds, _, _ = method_events(run_dir, source, vid)
        dur = float(row["duration_s"])
        cands = E.merge_preds([p for p in preds if p.get("ingredient")])
        for k, p in enumerate(cands):
            if str(k) in res["checks"]:
                continue
            a, b = max(0.0, p["time_s"] - m["half_window_s"]), min(dur, p["time_s"] + m["half_window_s"])
            clip = make_clip(ROOT / row["path"], cache / f"{vid}_v_{a:.1f}_{b:.1f}_{m['fps']}_{m['long_side']}.mp4",
                             m["fps"], m["long_side"], a, b)
            prompt = CFG["prompts"][m["prompt"]].replace("{t}", f"{p['time_s']:.1f}").replace(
                "{ingredient}", str(p["ingredient"])).replace("{a}", f"{a:.1f}").replace("{b}", f"{b:.1f}")
            rc = gemini(key, [video_part(clip, m["fps"]), {"text": prompt}],
                        run_dir / "calls" / method / vid / f"check{k:03d}", m.get("media_resolution"))
            res["calls"].append({"check": k, "receipt": rc})
            res["checks"][str(k)] = {"candidate": p, "answer": parse_json(rc["text"] or "")}
            dump(out, res)
            print(method, vid, k, p["time_s"], p["ingredient"], "->", (rc["text"] or "")[:100].replace("\n", " "))
        final = []
        for k, c in res["checks"].items():
            for e in items(c["answer"], "events") if c["answer"] is not None else [dict(time_s=c["candidate"]["time_s"], ingredient=c["candidate"]["ingredient"])]:
                try:
                    final.append({"time_s": float(e["time_s"]), "ingredient": e.get("ingredient")})
                except Exception:
                    pass
        res["final_events"] = final
        dump(out, res)


# ---------------------------------------------------------------- 채점

def total_tokens(run_dir, method, vid):
    m = CFG["methods"][method]
    _, tok, calls = method_events(run_dir, method, vid)
    if m.get("kind") == "verify":
        _, t2, c2 = method_events(run_dir, m["from"], vid)
        tok, calls = tok + t2, calls + c2
    if m.get("kind") == "ensemble":
        for v in m["views"]:
            _, t2, c2 = method_events(run_dir, v, vid)
            tok, calls = tok + t2, calls + c2
    return tok, calls


def cmd_score(run_dir, split):
    out = {"run": run_dir.name, "split": split, "evaluator_sha256": sha256_file(HERE / "evaluate.py"),
           "config_sha256": sha256_file(HERE / "config.yaml"), "run_py_sha256": sha256_file(HERE / "run.py"),
           "split_sha256": sha256_file(HERE / "split.yaml"), "methods": {}}
    for method in CFG["methods"]:
        vids = []
        tok_sum = call_sum = 0
        for row in rows(split):
            preds, _, _ = method_events(run_dir, method, row["video_id"])
            if preds is None:
                continue
            tok, calls = total_tokens(run_dir, method, row["video_id"])
            tok_sum += tok
            call_sum += calls
            ev = E.evaluate(preds, E.gt_events(labels(row)))
            vids.append({"video_id": row["video_id"], "dish": row["dish"],
                         "annotation_sha256": sha256_file(ROOT / row["annotation_path"]), "tokens": tok, **ev})
        if not vids:
            continue
        s = E.summarize(vids) | {"videos": len(vids), "tokens_incl_upstream": tok_sum, "calls_incl_upstream": call_sum}
        out["methods"][method] = {"summary": s, "videos": vids}
        print(f"{method:24s}", json.dumps({k: s[k] for k in ('videos', 'gt_events', 'pred_events', 'time_recall', 'recall_category', 'recall_strict', 'precision_outside_lower_bound', 'tokens_incl_upstream', 'calls_incl_upstream')}))
    dump(run_dir / "result.json", out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["rescore", "video", "frames", "ensemble", "verify", "score"])
    ap.add_argument("--split", choices=["dev", "test"], required=True)
    ap.add_argument("--run")
    ap.add_argument("--method")
    ap.add_argument("--env")
    a = ap.parse_args()
    if a.command == "rescore":
        return cmd_rescore(a.split)
    run_dir = HERE / "runs" / a.run
    if a.command == "score":
        return cmd_score(run_dir, a.split)
    key = api_key(a.env)
    if a.command == "video":
        cmd_video(run_dir, a.split, key, a.method)
    elif a.command == "frames":
        cmd_frames(run_dir, a.split, key, a.method)
    elif a.command == "ensemble":
        cmd_ensemble(run_dir, a.split, key, a.method)
    else:
        cmd_verify(run_dir, a.split, key, a.method, CFG["methods"][a.method]["from"])


if __name__ == "__main__":
    sys.exit(main())
