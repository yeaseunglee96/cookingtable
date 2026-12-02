"""5단계 하이브리드 파이프라인(로컬 + 선택적 Gemini)과 1fps Gemini 단독 기준선 비교.

단계:
  python run.py local    --run <id>   # Stage 1~3, 5와 CLIP 신뢰도 (API 호출 없음)
  python run.py vlm      --run <id>   # Stage 4: 신뢰도 < 임계값 이벤트만 Gemini 크롭 1장
  python run.py baseline --run <id>   # 기준선: 전 구간 1fps 프레임을 Gemini로 판독
  python run.py score    --run <id>   # 사람 검수 라벨로 채점 → result.json, report.md

저장소 루트 기준 경로를 쓰며, Gemini 키는 --env 로 지정한 비공개 .env에서만 읽는다.
"""
import argparse
import base64
import csv
import hashlib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import cv2
import numpy as np
import yaml

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2] if (HERE.parents[2] / "Dataset").exists() else Path(os.environ["S15_ROOT"])
CONFIG_NAME = next((a.split("=", 1)[1] for a in sys.argv if a.startswith("--config=")), "config.yaml")
CFG = yaml.safe_load((HERE / CONFIG_NAME).read_text(encoding="utf-8"))


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def dump(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def load(path, default=None):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def manifest_rows():
    with (ROOT / "Dataset/manifest.csv").open(encoding="utf-8", newline="") as f:
        rows = {r["video_id"]: r for r in csv.DictReader(f)}
    return [rows[v] for v in CFG["videos"]]


def read_labels(row):
    with (ROOT / row["annotation_path"]).open(encoding="utf-8-sig", newline="") as f:
        return [(float(r["start_s"]), float(r["end_s"]), r["label"]) for r in csv.DictReader(f)]


# ---------------------------------------------------------------- 프레임 디코딩

def decode(video, fps, long_side):
    cap = cv2.VideoCapture(str(video))
    native = cap.get(cv2.CAP_PROP_FPS)
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    times, frames, idx, next_t = [], [], 0, 0.0
    while True:
        ok = cap.grab()
        if not ok:
            break
        t = idx / native
        if t + 1e-6 >= next_t:
            ok, img = cap.retrieve()
            if ok:
                h, w = img.shape[:2]
                s = long_side / max(h, w)
                frames.append(cv2.resize(img, (round(w * s), round(h * s)), interpolation=cv2.INTER_AREA))
                times.append(round(t, 3))
            next_t += 1.0 / fps
        idx += 1
    cap.release()
    return np.array(times), frames, native, n


def grab_full(video, t):
    cap = cv2.VideoCapture(str(video))
    cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
    ok, img = cap.read()
    cap.release()
    return img if ok else None


def jpeg(img, long_side=None, quality=90):
    if long_side:
        h, w = img.shape[:2]
        s = min(1.0, long_side / max(h, w))
        img = cv2.resize(img, (round(w * s), round(h * s)), interpolation=cv2.INTER_AREA)
    return cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, quality])[1].tobytes()


def peaks(score, times, min_dist_s, thresh):
    idx = [i for i in range(1, len(score) - 1)
           if score[i] >= thresh and score[i] >= score[i - 1] and score[i] >= score[i + 1]]
    idx.sort(key=lambda i: -score[i])
    out = []
    for i in idx:
        if all(abs(times[i] - times[j]) >= min_dist_s for j in out):
            out.append(i)
    return sorted(out)


# ---------------------------------------------------------------- Stage 1

def stage1(video, times, frames):
    from scenedetect import ContentDetector, detect
    c = CFG["stage1"]
    t0 = time.time()
    scenes = detect(str(video), ContentDetector(threshold=c["scene_threshold"]))
    cuts = [round(s[0].get_seconds(), 3) for s in scenes[1:]]
    t_scene = time.time() - t0

    t0 = time.time()
    gray = [cv2.cvtColor(cv2.resize(f, (320, round(320 * f.shape[0] / f.shape[1]))), cv2.COLOR_BGR2GRAY) for f in frames]
    flow = [0.0]
    diff = [0.0]
    for a, b in zip(gray[:-1], gray[1:]):
        fl = cv2.calcOpticalFlowFarneback(a, b, None, 0.5, 3, 15, 3, 5, 1.2, 0)
        flow.append(float(np.linalg.norm(fl, axis=2).mean()))
        diff.append(float(np.abs(a.astype(np.int16) - b.astype(np.int16)).mean()))
    flow, diff = np.array(flow), np.array(diff)
    motion = flow / (flow.max() + 1e-9) + diff / (diff.max() + 1e-9)
    thresh = float(np.percentile(motion, c["keep_percentile"]))
    keep = motion >= thresh
    sharp = np.array([cv2.Laplacian(g, cv2.CV_64F).var() for g in gray])
    motion_peaks = peaks(motion, times, 2.0, thresh)
    keyframes = []
    for i in motion_peaks:
        win = [j for j in range(len(times)) if abs(times[j] - times[i]) <= c["sharp_window_s"]]
        keyframes.append(int(max(win, key=lambda j: sharp[j])))
    return {
        "scene_cuts_s": cuts,
        "motion": motion.round(4).tolist(), "keep": keep.tolist(), "keep_threshold": thresh,
        "sharpness": sharp.round(2).tolist(),
        "motion_peaks_s": [float(times[i]) for i in motion_peaks],
        "keyframes_s": [float(times[i]) for i in keyframes],
        "kept_frames": int(keep.sum()), "total_frames": len(times),
        "elapsed_s": {"scenedetect": round(t_scene, 2), "motion_sharpness": round(time.time() - t0, 2)},
    }


# ---------------------------------------------------------------- Stage 2·3

def box_inter(a, b):
    w = min(a[2], b[2]) - max(a[0], b[0])
    h = min(a[3], b[3]) - max(a[1], b[1])
    return max(0.0, w) * max(0.0, h)


def area(a):
    return max(0.0, a[2] - a[0]) * max(0.0, a[3] - a[1])


def detect_track(frames, keep):
    from ultralytics import YOLOWorld
    c = CFG["stage2"]
    model = YOLOWorld(c["yolo_weights"])
    model.set_classes(c["classes"])
    out = []
    t0 = time.time()
    for f, k in zip(frames, keep):
        if not k:
            out.append(None)
            continue
        r = model.track(f, persist=True, tracker=CFG["stage3"]["tracker"], conf=c["conf"], verbose=False)[0]
        dets = []
        for b in r.boxes:
            dets.append({"cls": c["classes"][int(b.cls)], "conf": round(float(b.conf), 3),
                         "id": int(b.id) if b.id is not None else None,
                         "box": [round(float(v), 1) for v in b.xyxy[0].tolist()]})
        out.append(dets)
    return out, round(time.time() - t0, 2)


def frame_action(dets):
    """손-물체 겹침 규칙. 100DOH Holding/Empty 판정의 대체이며 HOI 모델 출력이 아니다."""
    c = CFG["stage2"]
    if not dets:
        return "idle", None
    hands = [d for d in dets if d["cls"] == "hand"]
    pans = sorted([d for d in dets if d["cls"] in c["pan_classes"]], key=lambda d: -d["conf"])
    pan = pans[0] if pans else None
    label = "idle"
    for h in hands:
        hb = h["box"]
        held = {d["cls"] for d in dets if d is not h and d["cls"] not in c["pan_classes"] and d["cls"] != "hand"
                and box_inter(hb, d["box"]) / max(1.0, min(area(hb), area(d["box"]))) >= 0.3}
        in_pan = pan is not None and box_inter(hb, pan["box"]) / max(1.0, area(hb)) >= 0.2
        if in_pan and held & set(c["hold_classes"]):
            return "adding", pan
        if "knife" in held and any(d["cls"] == "cutting board" for d in dets):
            label = "cutting"
        elif in_pan and label == "idle":
            label = "stirring"
    return label, pan


def smooth(labels, times):
    c = CFG["stage5"]
    dt = times[1] - times[0]
    half = max(1, round(c["vote_window_s"] / dt / 2))
    voted = []
    for i in range(len(labels)):
        win = labels[max(0, i - half): i + half + 1]
        voted.append(max(set(win), key=lambda v: (win.count(v), v == labels[i])))
    runs = []
    for i, l in enumerate(voted):
        if runs and runs[-1][2] == l:
            runs[-1][1] = i
        else:
            runs.append([i, i, l])
    merged = []
    for r in runs:
        dur = (r[1] - r[0] + 1) * dt
        if merged and dur < c["min_run_s"]:
            merged[-1][1] = r[1]
        elif merged and merged[-1][2] == r[2]:
            merged[-1][1] = r[1]
        else:
            merged.append(r)
    return [{"start_s": float(times[a]), "end_s": float(times[b] + dt), "label": l} for a, b, l in merged]


# ---------------------------------------------------------------- X3D

def x3d_boundaries(times, frames):
    import torch
    c = CFG["stage2"]
    t0 = time.time()
    model = torch.hub.load("facebookresearch/pytorchvideo", c["x3d_model"], pretrained=True).eval().cuda()
    mean, std = torch.tensor([0.45] * 3).view(3, 1, 1, 1), torch.tensor([0.225] * 3).view(3, 1, 1, 1)
    side = 182
    proc = []
    for f in frames:
        h, w = f.shape[:2]
        s = side / min(h, w)
        g = cv2.resize(f, (round(w * s), round(h * s)))
        y, x = (g.shape[0] - side) // 2, (g.shape[1] - side) // 2
        proc.append(cv2.cvtColor(g[y:y + side, x:x + side], cv2.COLOR_BGR2RGB))
    proc = np.stack(proc)
    centers = np.arange(0, times[-1] + 1e-6, 0.5)
    emb = []
    n = c["x3d_frames"]
    with torch.no_grad():
        for tc in centers:
            i = int(np.argmin(np.abs(times - tc)))
            idx = np.clip(np.arange(i - n // 2, i - n // 2 + n), 0, len(proc) - 1)
            clip = torch.from_numpy(proc[idx]).permute(3, 0, 1, 2).float() / 255.0
            clip = ((clip - mean) / std).unsqueeze(0).cuda()
            emb.append(torch.log_softmax(model(clip), 1)[0].cpu().numpy())
    emb = np.array(emb)
    emb = emb / np.linalg.norm(emb, axis=1, keepdims=True)
    gap = round(c["x3d_boundary_gap_s"] / 0.5)
    score = np.zeros(len(centers))
    for i in range(gap, len(centers) - gap):
        score[i] = 1 - float(emb[i - gap] @ emb[i + gap])
    thr = float(score.mean() + score.std())
    pk = peaks(score, centers, c["x3d_peak_min_distance_s"], thr)
    return {"boundaries_s": [float(centers[i]) for i in pk], "score": score.round(4).tolist(),
            "elapsed_s": round(time.time() - t0, 2)}


# ---------------------------------------------------------------- Stage 4 (로컬 CLIP)

def roi_crop(full, pan_box_work, work_shape):
    h, w = full.shape[:2]
    if pan_box_work is None:
        return full[h // 4: 3 * h // 4, w // 4: 3 * w // 4], False
    s = w / work_shape[1]
    x1, y1, x2, y2 = [v * s for v in pan_box_work]
    cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
    bw, bh = (x2 - x1) * CFG["stage3"]["roi_scale"], (y2 - y1) * CFG["stage3"]["roi_scale"]
    xa, ya = int(max(0, cx - bw / 2)), int(max(0, cy - bh / 2))
    xb, yb = int(min(w, cx + bw / 2)), int(min(h, cy + bh / 2))
    return full[ya:yb, xa:xb], True


class Clip:
    def __init__(self):
        from transformers import CLIPModel, CLIPProcessor
        name = CFG["stage4"]["clip_model"]
        self.model = CLIPModel.from_pretrained(name).eval().cuda()
        self.proc = CLIPProcessor.from_pretrained(name)
        self.vocab = CFG["stage4"]["vocabulary"]

    def __call__(self, bgr):
        import torch
        from PIL import Image
        img = Image.fromarray(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))
        texts = [f"a photo of {v} being added to a cooking pan" for v in self.vocab]
        inp = self.proc(text=texts, images=img, return_tensors="pt", padding=True).to("cuda")
        with torch.no_grad():
            p = self.model(**inp).logits_per_image.softmax(1)[0].cpu().numpy()
        i = int(p.argmax())
        return self.vocab[i], float(p[i])


# ---------------------------------------------------------------- local 명령

def cmd_local(run_dir):
    clip = Clip()
    for row in manifest_rows():
        vid = row["video_id"]
        out_path = run_dir / "videos" / vid / "local.json"
        if out_path.exists():
            print(vid, "skip (cached)")
            continue
        video = ROOT / row["path"]
        t0 = time.time()
        times, frames, native, n = decode(video, CFG["analysis_fps"], CFG["work_long_side"])
        t_decode = time.time() - t0
        s1 = stage1(video, times, frames)
        dets, t_det = detect_track(frames, s1["keep"])
        x3d = x3d_boundaries(times, frames)

        labels, pans, last_pan = [], [], None
        for d in dets:
            l, pan = frame_action(d)
            labels.append(l)
            if pan is not None:
                last_pan = pan["box"]          # Stage 3 메모리: 최근 팬 박스 유지
            pans.append(last_pan)
        segments = smooth(labels, times)
        boundaries = [s["start_s"] for s in segments[1:]]

        crops_dir = run_dir / "videos" / vid / "images"
        crops_dir.mkdir(parents=True, exist_ok=True)
        events = []
        motion = np.array(s1["motion"])
        sharp = np.array(s1["sharpness"])
        for k, seg in enumerate([s for s in segments if s["label"] == "adding"]):
            inside = [i for i in range(len(times)) if seg["start_s"] <= times[i] < seg["end_s"]]
            pk = max(inside, key=lambda i: motion[i])
            win = [i for i in range(len(times)) if abs(times[i] - times[pk]) <= CFG["stage1"]["sharp_window_s"]]
            kf = max(win, key=lambda i: sharp[i])
            full = grab_full(video, float(times[kf]))
            crop, has_pan = roi_crop(full, pans[kf], frames[kf].shape)
            name = f"event{k:02d}_{times[kf]:.2f}s.jpg"
            (crops_dir / name).write_bytes(jpeg(crop, CFG["gemini"]["crop_long_side"]))
            ing, conf = clip(crop)
            events.append({"event": k, "segment": seg, "time_s": seg["end_s"], "keyframe_s": float(times[kf]),
                           "crop": f"images/{name}", "crop_from_pan": has_pan, "crop_shape": list(crop.shape[:2]),
                           "local_ingredient": ing, "local_confidence": round(conf, 4),
                           "route": "local" if conf >= CFG["stage4"]["confidence_threshold"] else "vlm"})
        res = {"video_id": vid, "path": row["path"], "native_fps": native, "native_frames": n,
               "analysis_times_s": times.tolist(), "stage1": s1, "detections": dets, "x3d": x3d,
               "frame_labels": labels, "segments": segments, "segment_boundaries_s": boundaries,
               "events": events,
               "elapsed_s": {"decode": round(t_decode, 2), "detect_track": t_det, "total": round(time.time() - t0, 2)}}
        dump(out_path, res)
        print(vid, f"kept {s1['kept_frames']}/{s1['total_frames']}", f"events {len(events)}",
              f"vlm {sum(e['route'] == 'vlm' for e in events)}", f"{res['elapsed_s']['total']}s")


def cmd_candidates(run_dir, from_dir):
    """v2(사후 변형): v1의 Stage 1~3 결과를 재사용해 움직임 피크 키프레임을 후보로 Stage 4에 보낸다."""
    clip = Clip()
    for row in manifest_rows():
        vid = row["video_id"]
        out_path = run_dir / "videos" / vid / "local.json"
        if out_path.exists():
            continue
        src = load(from_dir / "videos" / vid / "local.json")
        video = ROOT / row["path"]
        times = np.array(src["analysis_times_s"])
        first = cv2.VideoCapture(str(video))
        work_shape = (round(CFG["work_long_side"] * first.get(cv2.CAP_PROP_FRAME_HEIGHT) / max(first.get(cv2.CAP_PROP_FRAME_WIDTH), first.get(cv2.CAP_PROP_FRAME_HEIGHT))),
                      round(CFG["work_long_side"] * first.get(cv2.CAP_PROP_FRAME_WIDTH) / max(first.get(cv2.CAP_PROP_FRAME_WIDTH), first.get(cv2.CAP_PROP_FRAME_HEIGHT))))
        first.release()
        pans, last_pan = [], None
        for d in src["detections"]:
            ps = sorted([x for x in (d or []) if x["cls"] in CFG["stage2"]["pan_classes"]], key=lambda x: -x["conf"])
            if ps:
                last_pan = ps[0]["box"]
            pans.append(last_pan)
        img_dir = run_dir / "videos" / vid / "images"
        img_dir.mkdir(parents=True, exist_ok=True)
        events = []
        t0 = time.time()
        for k, kt in enumerate(src["stage1"]["keyframes_s"]):
            i = int(np.argmin(np.abs(times - kt)))
            full = grab_full(video, kt)
            crop, has_pan = roi_crop(full, pans[i], work_shape)
            name = f"event{k:03d}_{kt:.2f}s.jpg"
            (img_dir / name).write_bytes(jpeg(crop, CFG["gemini"]["crop_long_side"]))
            ing, conf = clip(crop)
            events.append({"event": k, "time_s": kt, "keyframe_s": kt, "crop": f"images/{name}",
                           "crop_from_pan": has_pan, "crop_shape": list(crop.shape[:2]),
                           "local_ingredient": ing, "local_confidence": round(conf, 4),
                           "route": "local" if conf >= CFG["stage4"]["confidence_threshold"] else "vlm"})
        res = {k: src[k] for k in ("video_id", "path", "native_fps", "native_frames", "analysis_times_s",
                                   "stage1", "x3d", "frame_labels", "segments", "segment_boundaries_s")}
        res["detections"] = src["detections"]
        res["derived_from_run"] = from_dir.name
        res["events"] = events
        res["elapsed_s"] = dict(src["elapsed_s"], candidates_clip=round(time.time() - t0, 2))
        dump(out_path, res)
        print(vid, "candidates", len(events), "vlm", sum(e["route"] == "vlm" for e in events))


# ---------------------------------------------------------------- Gemini

def api_key(env_path):
    for line in Path(env_path).read_text(encoding="utf-8").splitlines():
        if line.strip().startswith("GEMINI_API_KEY="):
            return line.split("=", 1)[1].strip().strip('"').strip("'")
    raise SystemExit("GEMINI_API_KEY 없음")


def gemini(key, parts, call_dir, json_mode):
    g = CFG["gemini"]
    cfg = {"temperature": g["temperature"], "maxOutputTokens": g["max_output_tokens"],
           "thinkingConfig": {"thinkingLevel": g["thinking_level"].upper()}}
    if json_mode:
        cfg["responseMimeType"] = "application/json"
    manifest = [p if "text" in p else {"image_sha256": hashlib.sha256(base64.b64decode(p["inlineData"]["data"])).hexdigest(),
                                       "bytes": len(base64.b64decode(p["inlineData"]["data"]))} for p in parts]
    dump(call_dir / "request_manifest.json", {"model": g["model"], "thinking_level": g["thinking_level"],
                                              "generation_config": cfg, "parts": manifest})
    body = json.dumps({"contents": [{"role": "user", "parts": parts}], "generationConfig": cfg}).encode()
    req = urllib.request.Request(
        f"https://generativelanguage.googleapis.com/v1beta/models/{g['model']}:generateContent",
        data=body, headers={"Content-Type": "application/json", "x-goog-api-key": key})
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            status, resp = r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        status, resp = e.code, {"error_body": e.read().decode("utf-8", "replace")[:2000]}
    except Exception as e:  # 네트워크 오류도 실패 기록으로 남긴다
        status, resp = None, {"error": repr(e)}
    text = None
    try:
        text = "".join(p.get("text", "") for p in resp["candidates"][0]["content"]["parts"] if not p.get("thought"))
    except Exception:
        pass
    receipt = {"requested_model": g["model"], "actual_model": resp.get("modelVersion"),
               "thinking_level": g["thinking_level"], "http_status": status,
               "elapsed_s": round(time.time() - t0, 2), "usage": resp.get("usageMetadata"),
               "finish_reason": (resp.get("candidates") or [{}])[0].get("finishReason"), "text": text}
    dump(call_dir / "response.json", resp)
    dump(call_dir / "receipt.json", receipt)
    return receipt


def b64part(img_bytes):
    return {"inlineData": {"mimeType": "image/jpeg", "data": base64.b64encode(img_bytes).decode()}}


def cmd_vlm(run_dir, key):
    prompt = CFG["stage4"]["prompt"]
    for row in manifest_rows():
        vid = row["video_id"]
        path = run_dir / "videos" / vid / "local.json"
        res = load(path)
        for e in res["events"]:
            if e["route"] != "vlm" or e.get("vlm"):
                continue
            img = (run_dir / "videos" / vid / e["crop"]).read_bytes()
            rc = gemini(key, [b64part(img), {"text": prompt}], run_dir / "calls" / vid / f"event{e['event']:02d}", False)
            e["vlm"] = rc
            dump(path, res)
            print(vid, e["event"], rc["http_status"], rc["text"])


def cmd_baseline(run_dir, key):
    b = CFG["baseline"]
    for row in manifest_rows():
        vid = row["video_id"]
        out_path = run_dir / "baseline" / vid / "baseline.json"
        res = load(out_path, {"video_id": vid, "calls": []})
        times, frames, _, _ = decode(ROOT / row["path"], b["fps"], b["long_side"])
        chunks = [list(range(i, min(i + b["frames_per_call"], len(times)))) for i in range(0, len(times), b["frames_per_call"])]
        done = {c["chunk"] for c in res["calls"] if c["receipt"]["http_status"] == 200 and c["receipt"]["text"]}
        for ci, chunk in enumerate(chunks):
            if ci in done:
                continue
            parts = []
            for i in chunk:
                parts += [{"text": f"video_time_s={times[i]:.1f}"}, b64part(jpeg(frames[i]))]
            parts.append({"text": b["prompt"]})
            attempt = sum(c["chunk"] == ci for c in res["calls"])
            rc = gemini(key, parts, run_dir / "calls" / vid / f"baseline_{ci:03d}_a{attempt}", True)
            res["calls"].append({"chunk": ci, "attempt": attempt, "times_s": [float(times[i]) for i in chunk], "receipt": rc})
            dump(out_path, res)
            print(vid, ci, rc["http_status"], (rc["text"] or "")[:120])


# ---------------------------------------------------------------- 채점

def gt_events(labels):
    rx = re.compile(CFG["evaluation"]["adding_label_regex"], re.I)
    out = []
    for s, e, l in labels:
        if rx.search(l.strip()):
            ing = re.sub(rx, "", l.strip()).strip()
            ing = re.sub(r"\band cooking\b.*$", "", ing, flags=re.I).strip(" ,")
            out.append({"start_s": s, "end_s": e, "label": l, "ingredient": ing})
    return out


def toks(text):
    words = re.findall(r"[a-z]+", text.lower())
    stop = {"the", "a", "an", "and", "of", "to", "into", "in", "some", "marinated", "dark", "chopped", "sliced"}
    out = set()
    for w in words:
        if w in stop:
            continue
        out.add(w)
        if w.endswith("es"):
            out.add(w[:-2])
        if w.endswith("s"):
            out.add(w[:-1])
    return out


def ingredient_ok(pred, gt_text):
    if not pred:
        return False
    allowed = toks(gt_text)
    for key, syn in CFG["evaluation"]["synonyms"].items():
        if key in gt_text.lower() or toks(key) & allowed:
            for s in syn:
                allowed |= toks(s)
    return bool(toks(pred) & allowed)


def merge_preds(preds):
    gap = CFG["evaluation"]["merge_predictions_s"]
    out = []
    for p in sorted(preds, key=lambda p: p["time_s"]):
        if out and p["time_s"] - out[-1]["last_s"] <= gap:
            out[-1]["last_s"] = p["time_s"]
            out[-1]["ingredients"].append(p["ingredient"])
        else:
            out.append({"time_s": p["time_s"], "last_s": p["time_s"], "ingredients": [p["ingredient"]]})
    for o in out:
        ing = [i for i in o["ingredients"] if i]
        o["ingredient"] = max(set(ing), key=ing.count) if ing else None
    return out


def match_events(preds, gts):
    tol = CFG["evaluation"]["event_tolerance_s"]
    used, pairs = set(), []
    for p in preds:
        for j, g in enumerate(gts):
            if j not in used and g["start_s"] - tol <= p["time_s"] <= g["end_s"] + tol:
                used.add(j)
                pairs.append((p, g))
                break
    correct = sum(ingredient_ok(p["ingredient"], g["ingredient"]) for p, g in pairs)
    return {"gt": len(gts), "pred": len(preds), "matched": len(pairs), "ingredient_correct": correct,
            "pairs": [{"pred_s": p["time_s"], "pred_ingredient": p["ingredient"], "gt": g["label"],
                       "gt_start_s": g["start_s"], "ingredient_ok": ingredient_ok(p["ingredient"], g["ingredient"])}
                      for p, g in pairs]}


def match_boundaries(pred, gt, tol):
    used, hits = set(), 0
    for g in gt:
        cand = [(abs(p - g), i) for i, p in enumerate(pred) if i not in used and abs(p - g) <= tol]
        if cand:
            used.add(min(cand)[1])
            hits += 1
    return {"tol_s": tol, "gt": len(gt), "pred": len(pred), "hits": hits}


def usage_sum(receipts):
    keys = ["promptTokenCount", "candidatesTokenCount", "thoughtsTokenCount", "totalTokenCount"]
    tot = {k: 0 for k in keys}
    missing = 0
    for r in receipts:
        u = r.get("usage")
        if not u:
            missing += 1
            continue
        for k in keys:
            tot[k] += u.get(k, 0) or 0
    tot["calls"] = len(receipts)
    tot["calls_without_usage"] = missing
    tot["actual_models"] = sorted({r.get("actual_model") or "unknown" for r in receipts})
    return tot


def first_word(text):
    if not text:
        return None
    w = re.findall(r"[A-Za-z][A-Za-z\- ]*", text.strip())
    w = w[0].strip().lower() if w else None
    return None if w in ("none", "nothing", "no") else w


def cmd_score(run_dir, base_dir):
    result = {"run_id": run_dir.name, "config": CONFIG_NAME, "config_sha256": sha256_file(HERE / CONFIG_NAME),
              "baseline_run": base_dir.name,
              "run_py_sha256": sha256_file(HERE / "run.py"), "videos": []}
    for row in manifest_rows():
        vid = row["video_id"]
        labels = read_labels(row)
        gts = gt_events(labels)
        gt_bounds = [s for s, _, _ in labels[1:]]
        loc = load(run_dir / "videos" / vid / "local.json")
        base = load(base_dir / "baseline" / vid / "baseline.json")
        v = {"video_id": vid, "dish": row["dish"], "annotation_path": row["annotation_path"],
             "annotation_sha256": sha256_file(ROOT / row["annotation_path"]),
             "annotation_status": row["annotation_status"], "gt_adding_events": gts}
        if loc:
            preds = []
            for e in loc["events"]:
                ing = e["local_ingredient"] if e["route"] == "local" else first_word((e.get("vlm") or {}).get("text"))
                if ing:  # 'none' 응답·파싱 실패는 투입 이벤트로 세지 않는다
                    preds.append({"time_s": e["time_s"], "ingredient": ing})
            v["pipeline_none_or_unparsed"] = len(loc["events"]) - len(preds)
            s1 = loc["stage1"]
            stage1_cands = sorted(set(s1["scene_cuts_s"]) | set(s1["motion_peaks_s"]))
            vlm_receipts = [e["vlm"] for e in loc["events"] if e.get("vlm")]
            n_frames = s1["total_frames"]
            v["pipeline"] = {
                "kept_frames": s1["kept_frames"], "total_frames": n_frames,
                "label_counts": {l: loc["frame_labels"].count(l) for l in set(loc["frame_labels"])},
                "frames_with_hand": sum(1 for d in loc["detections"] if d and any(x["cls"] == "hand" for x in d)),
                "frames_with_pan": sum(1 for d in loc["detections"] if d and any(x["cls"] in CFG["stage2"]["pan_classes"] for x in d)),
                "events": len(loc["events"]), "routed_local": sum(e["route"] == "local" for e in loc["events"]),
                "routed_vlm": sum(e["route"] == "vlm" for e in loc["events"]),
                "crop_from_pan": sum(e["crop_from_pan"] for e in loc["events"]),
                "vlm_frames": len(vlm_receipts), "vlm_frame_share_of_4fps": round(len(vlm_receipts) / n_frames, 4),
                "event_eval": match_events(merge_preds(preds), gts),
                "boundaries": {
                    "stage1_candidates": [match_boundaries(stage1_cands, gt_bounds, t) for t in CFG["evaluation"]["boundary_tolerances_s"]],
                    "x3d_peaks": [match_boundaries(loc["x3d"]["boundaries_s"], gt_bounds, t) for t in CFG["evaluation"]["boundary_tolerances_s"]],
                    "stage5_segments": [match_boundaries(loc["segment_boundaries_s"], gt_bounds, t) for t in CFG["evaluation"]["boundary_tolerances_s"]],
                },
                "usage": usage_sum(vlm_receipts), "elapsed_s": loc["elapsed_s"],
                "x3d_elapsed_s": loc["x3d"]["elapsed_s"],
            }
        if base:
            preds, invalid = [], 0
            final = {}
            for c in base["calls"]:
                final[c["chunk"]] = c
            for c in final.values():
                try:
                    for e in json.loads(c["receipt"]["text"])["events"]:
                        preds.append({"time_s": float(e["time_s"]), "ingredient": e.get("ingredient")})
                except Exception:
                    invalid += 1
            receipts = [c["receipt"] for c in base["calls"]]
            v["baseline"] = {"frames": sum(len(c["times_s"]) for c in final.values()), "invalid_final_calls": invalid,
                             "event_eval": match_events(merge_preds(preds), gts), "usage": usage_sum(receipts)}
        result["videos"].append(v)

    def agg(kind, key):
        vs = [v[kind]["event_eval"] for v in result["videos"] if kind in v]
        return sum(x[key] for x in vs)
    summary = {}
    for kind in ("pipeline", "baseline"):
        if not any(kind in v for v in result["videos"]):
            continue
        gt, pred, m, ok = (agg(kind, k) for k in ("gt", "pred", "matched", "ingredient_correct"))
        tok = sum(v[kind]["usage"]["totalTokenCount"] for v in result["videos"] if kind in v)
        summary[kind] = {"gt_events": gt, "pred_events": pred, "matched": m, "ingredient_correct": ok,
                         "event_recall": round(m / gt, 4) if gt else None,
                         "event_precision": round(m / pred, 4) if pred else None,
                         "end_to_end_recall": round(ok / gt, 4) if gt else None,
                         "ingredient_acc_on_matched": round(ok / m, 4) if m else None,
                         "total_tokens": tok,
                         "calls": sum(v[kind]["usage"]["calls"] for v in result["videos"] if kind in v),
                         "calls_without_usage": sum(v[kind]["usage"]["calls_without_usage"] for v in result["videos"] if kind in v)}
    if "pipeline" in summary and "baseline" in summary and summary["baseline"]["total_tokens"]:
        summary["token_reduction_vs_baseline"] = round(1 - summary["pipeline"]["total_tokens"] / summary["baseline"]["total_tokens"], 4)
    result["summary"] = summary
    dump(run_dir / "result.json", result)
    print(json.dumps(summary, ensure_ascii=False, indent=2))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["local", "candidates", "vlm", "baseline", "score"])
    ap.add_argument("--from-run", help="candidates: Stage 1~3 결과를 가져올 v1 실행")
    ap.add_argument("--baseline-run", help="score: 기준선 결과가 있는 실행 (기본: 같은 실행)")
    ap.add_argument("--config", help="설정 파일 이름 (--config=<파일> 형식)")
    ap.add_argument("--run", required=True)
    ap.add_argument("--env", help="GEMINI_API_KEY가 든 비공개 .env 경로")
    a = ap.parse_args()
    run_dir = HERE / "runs" / a.run
    run_dir.mkdir(parents=True, exist_ok=True)
    if a.command == "local":
        cmd_local(run_dir)
    elif a.command == "candidates":
        cmd_candidates(run_dir, HERE / "runs" / a.from_run)
    elif a.command == "score":
        cmd_score(run_dir, HERE / "runs" / (a.baseline_run or a.run))
    else:
        key = api_key(a.env)
        (cmd_vlm if a.command == "vlm" else cmd_baseline)(run_dir, key)


if __name__ == "__main__":
    sys.exit(main())
