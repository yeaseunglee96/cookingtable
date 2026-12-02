"""Executable five-stage feasibility pilot on one provisionally labelled video.

Requires the workspace-local dependencies in work/deps and downloaded weights.
This is an integration test; ingredient release labels and calibrated confidence
scores do not exist, so it does not assert ingredient-identification accuracy.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import subprocess
import sys
import time
from functools import lru_cache
from pathlib import Path

BASE = Path(__file__).resolve().parent
REPO = BASE.parents[2]
os.environ.setdefault("YOLO_CONFIG_DIR", str(BASE / ".cache"))

import cv2
import numpy as np
import torch
from PIL import Image
from scenedetect import FrameTimecode
from scenedetect.detectors import ContentDetector
from torchvision.models.video import s3d, S3D_Weights
from ultralytics import YOLO

REFERENCE = BASE / "reference_provisional.json"
FPS = 4
WIDTH, HEIGHT = 320, 180
MIN_GAP = 3.0
CANDIDATES = 20
VLM_BUDGET = 6
FFMPEG = "ffmpeg"
WEIGHTS = REPO / "yolov8n.pt"
DEST = BASE / "result.json"
FRAMES_DIR = BASE / "review_frames"


def ranked_peaks(times, score, gap=3.0):
    inds = [i for i in range(1, len(score) - 1)
            if score[i] >= score[i - 1] and score[i] >= score[i + 1]]
    ordered = sorted(inds, key=lambda i: (-score[i], times[i]))
    selected = []
    for i in ordered:
        if all(abs(times[i] - times[j]) >= gap for j in selected):
            selected.append(i)
    return selected


def peak_score(energy, frames_per_second):
    onset = np.zeros_like(energy)
    span = max(1, round(frames_per_second))
    for i in range(1, len(energy)):
        onset[i] = max(0., energy[i] - np.median(energy[max(0, i-span):i]))
    return (0.5 * energy / (np.percentile(energy, 90) + 1e-9)
            + 0.5 * onset / (np.percentile(onset, 90) + 1e-9))


def diff_energy(a, b):
    binary = (cv2.absdiff(a, b) > 20).astype(np.float32)
    patches = [float(p.mean()) for row in np.array_split(binary, 4, axis=0)
               for p in np.array_split(row, 4, axis=1)]
    return float(np.mean(sorted(patches)[-4:]))


def match(boundaries, candidates, tolerance):
    gt, pred = tuple(sorted(boundaries)), tuple(sorted(candidates))
    @lru_cache(None)
    def solve(i, j):
        if i == len(gt) or j == len(pred):
            return (0, 0., ())
        options = [solve(i+1, j), solve(i, j+1)]
        err = abs(gt[i]-pred[j])
        if err <= tolerance:
            count, total, pairs = solve(i+1, j+1)
            options.append((count+1, total+err, ((gt[i], pred[j], err),)+pairs))
        return max(options, key=lambda x: (x[0], -x[1]))
    count, err, pairs = solve(0, 0)
    return {"found":count, "total":len(gt), "recall":count/len(gt) if gt else None,
            "mean_error_s":err/count if count else None,
            "missed_s":[g for g in gt if g not in {p[0] for p in pairs}],
            "matches":[{"label_s":a,"candidate_s":b,"error_s":e}
                       for a,b,e in pairs]}


def frames_at_4fps(path):
    cmd = [str(FFMPEG), "-hide_banner", "-loglevel", "error", "-threads", "2",
           "-i", str(path), "-an", "-sn", "-vf", f"fps={FPS},scale={WIDTH}:{HEIGHT}",
           "-f", "rawvideo", "-pix_fmt", "bgr24", "pipe:1"]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    frames = []
    size = WIDTH * HEIGHT * 3
    while (raw := proc.stdout.read(size)):
        if len(raw) != size:
            raise RuntimeError("partial raw frame")
        frames.append(np.frombuffer(raw, np.uint8).reshape(HEIGHT, WIDTH, 3).copy())
    err = proc.stderr.read().decode("utf-8", errors="replace")
    if proc.wait():
        raise RuntimeError(err)
    return frames


def unit(x):
    x = np.asarray(x, np.float64)
    q = np.percentile(x, 90)
    return np.clip(x / max(q, 1e-8), 0, 3)


def stage1(frames):
    scene = ContentDetector(threshold=27.0, min_scene_len=8)
    cuts = []
    diff, flow, sharp = [np.zeros(len(frames), np.float64) for _ in range(3)]
    patch_diff = np.zeros(len(frames), np.float64)
    prev = None
    for i, frame in enumerate(frames):
        # Exclude bottom captions and side overlays; keep central cooking region.
        cooking = frame[12:165, 26:275]
        cuts.extend(int(x.frame_num) for x in scene.process_frame(FrameTimecode(i, float(FPS)), cooking))
        gray = cv2.cvtColor(cooking, cv2.COLOR_BGR2GRAY)
        sharp[i] = cv2.Laplacian(gray, cv2.CV_64F).var()
        if prev is not None:
            diff[i] = np.abs(gray.astype(np.float32) - prev.astype(np.float32)).mean()
            patch_diff[i] = diff_energy(cv2.resize(gray,(160,160)),cv2.resize(prev,(160,160)))
            field = cv2.calcOpticalFlowFarneback(prev, gray, None, .5, 2, 11, 2, 5, 1.2, 0)
            flow[i] = np.median(cv2.magnitude(field[..., 0], field[..., 1]))
        prev = gray
    cut_signal = np.zeros(len(frames))
    cut_signal[cuts] = 1
    score = peak_score(patch_diff, FPS)
    # Preserve the established local patch-difference baseline, then spend spare
    # budget on flow and scene-cut candidates. No labels are read at this point.
    times=np.arange(len(frames))/FPS
    primary=ranked_peaks(times,score,gap=MIN_GAP)[:13]
    flow_rank=ranked_peaks(times,peak_score(flow,FPS),gap=MIN_GAP)
    selected=list(primary)
    for sequence in (flow_rank,cuts,ranked_peaks(times,score,gap=MIN_GAP)):
        for i in sequence:
            if len(selected)>=CANDIDATES:
                break
            if all(abs(times[i]-times[j])>=MIN_GAP for j in selected):
                selected.append(int(i))
        if len(selected)>=CANDIDATES:
            break
    selected = sorted(int(i) for i in selected)
    protected = {j for i in selected for j in range(max(0, i-2), min(len(frames), i+3))}
    coverage = set(range(0, len(frames), 16))
    kept = set(protected) | coverage | set(cuts)
    budget = max(len(kept), round(.5 * len(frames)))
    for i in np.argsort(-score):
        if len(kept) >= budget:
            break
        kept.add(int(i))
    candidates = []
    for i in selected:
        nearby = range(max(0, i-2), min(len(frames), i+3))
        k = max(nearby, key=lambda j: sharp[j])
        candidates.append({"time_s": i/FPS, "frame_index": i, "score": round(float(score[i]), 4),
                           "clear_frame_index": k, "clear_frame_s": k/FPS,
                           "difference": round(float(diff[i]), 4),
                           "flow": round(float(flow[i]), 4),
                           "laplacian_variance": round(float(sharp[k]), 2)})
    return candidates, cuts, sorted(kept)


def stage2_3(frames, candidates):
    import mediapipe as mp
    model = YOLO(str(WEIGHTS))
    hands = mp.solutions.hands.Hands(static_image_mode=False, max_num_hands=2,
                                     min_detection_confidence=.4)
    weights = S3D_Weights.KINETICS400_V1
    video_model = s3d(weights=weights).eval().to("cuda" if torch.cuda.is_available() else "cpu")
    device = next(video_model.parameters()).device
    selected_idx = {c["frame_index"] for c in candidates}
    landmarks = {}
    tracks = {}
    counts = {}
    start = time.perf_counter()
    # True ByteTrack inference over the whole 4fps stream, not isolated keyframes.
    for i, frame in enumerate(frames):
        result = model.track(frame, persist=True, tracker="bytetrack.yaml", conf=.2,
                             imgsz=416, device=0 if torch.cuda.is_available() else "cpu",
                             verbose=False)[0]
        boxes = []
        if result.boxes is not None:
            for b in result.boxes:
                cls = int(b.cls.item())
                boxes.append({"class": model.names[cls], "confidence": round(float(b.conf.item()), 3),
                              "track_id": int(b.id.item()) if b.id is not None else None,
                              "xyxy": [round(float(v), 1) for v in b.xyxy[0].tolist()]})
        counts[i] = len(boxes)
        if i in selected_idx:
            tracks[i] = boxes
            hr = hands.process(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
            landmarks[i] = []
            if hr.multi_hand_landmarks:
                for hand in hr.multi_hand_landmarks:
                    wrist = hand.landmark[0]
                    landmarks[i].append([round(wrist.x, 3), round(wrist.y, 3)])
    hands.close()
    track_runtime = time.perf_counter()-start
    # Kinetics labels are diagnostic. They are not probabilities of ingredient addition.
    s3d_start = time.perf_counter()
    for c in candidates:
        i = c["frame_index"]
        window = [frames[min(len(frames)-1, max(0, i+j))] for j in range(-8, 8)]
        arr = np.stack([cv2.cvtColor(cv2.resize(f, (224, 224)), cv2.COLOR_BGR2RGB)
                        for f in window])
        inp = weights.transforms()(torch.from_numpy(arr).permute(0,3,1,2))[None].to(device)
        with torch.inference_mode():
            logits = video_model(inp)[0]
        k = int(logits.argmax())
        c["stage2"] = {"hands_wrist_xy_normalized": landmarks[i],
                       "s3d_kinetics_top1": weights.meta["categories"][k],
                       "s3d_top1_softmax": round(float(logits.softmax(0)[k]), 3),
                       "yolo_detections": tracks[i]}
        # YOLOv8 COCO has no pan class; this is a documented fixed fallback ROI.
        preferred = [b for b in tracks[i] if b["class"] in
                     {"bowl", "broccoli", "carrot", "bottle", "cup"}
                     and b["xyxy"][1] >= 35 and b["xyxy"][3] >= 80]
        if preferred:
            chosen = max(preferred, key=lambda b: b["confidence"])
            x1,y1,x2,y2 = chosen["xyxy"]
            pad = .5 * max(x2-x1, y2-y1)
            roi = [max(0,int(x1-pad)), max(0,int(y1-pad)),
                   min(WIDTH,int(x2+pad)), min(HEIGHT,int(y2+pad))]
            source = "detected_object_padded"
        else:
            roi = [26,12,275,165]
            source = "fixed_cooking_region_fallback"
        c["stage3"] = {"roi_xyxy_320x180":roi,"roi_source":source,
                       "track_ids":[b["track_id"] for b in tracks[i] if b["track_id"] is not None]}
        # Confidence gate is deliberately conservative without a calibrated event classifier.
        c["local_ingredient_addition_confidence"] = None
    return {"yolo_bytetrack_mediapipe_s":track_runtime,
            "s3d_s":time.perf_counter()-s3d_start,
            "frames_with_yolo_detection":sum(bool(x) for x in counts.values()),
            "total_yolo_detections":sum(counts.values()),
            "candidate_with_hand_landmark":sum(bool(landmarks[c["frame_index"]]) for c in candidates)}


def stage4(frames, candidates, use_vlm):
    rank = sorted(candidates, key=lambda c:c["score"], reverse=True)[:VLM_BUDGET]
    for c in candidates:
        c["routing"] = "local_unresolved"
        c["vlm_output"] = None
    if not use_vlm:
        return {"vlm_calls":0,"status":"not_run"}
    from transformers import AutoProcessor, AutoModelForImageTextToText
    model_id = "HuggingFaceTB/SmolVLM2-500M-Video-Instruct"
    processor = AutoProcessor.from_pretrained(model_id, local_files_only=True)
    model = AutoModelForImageTextToText.from_pretrained(model_id, local_files_only=True,
                                                        torch_dtype=torch.float16).to("cuda").eval()
    FRAMES_DIR.mkdir(exist_ok=True)
    t0=time.perf_counter()
    token_count=0
    for c in rank:
        i=c["clear_frame_index"]
        x1,y1,x2,y2=c["stage3"]["roi_xyxy_320x180"]
        rgb=cv2.cvtColor(frames[i][y1:y2,x1:x2],cv2.COLOR_BGR2RGB)
        img=Image.fromarray(rgb)
        image_path=FRAMES_DIR / f"candidate_{c['frame_index']:04d}.jpg"
        img.save(image_path)
        c["review_image"] = str(image_path)
        messages=[{"role":"user","content":[{"type":"image","image":img},
            {"type":"text","text":"Ignore any writing. Look only at the cooking pan and visible food. Is an ingredient visibly entering the pan in this exact image? Reply ADDING followed by the specific visible food name, NONE, or UNCERTAIN. If the image does not prove an addition, reply UNCERTAIN."}]}]
        try:
            inputs=processor.apply_chat_template(messages,add_generation_prompt=True,tokenize=True,
                return_dict=True,return_tensors="pt").to(model.device,dtype=torch.float16)
            token_count += int(inputs["input_ids"].numel())
            with torch.inference_mode():
                generated=model.generate(**inputs,do_sample=False,max_new_tokens=30)
            tail=generated[0,inputs["input_ids"].shape[-1]:]
            answer=processor.decode(tail,skip_special_tokens=True).strip()
            c["vlm_output"]=answer
            c["routing"]="vlm_local"
        except Exception as exc:
            c["vlm_output"]=f"ERROR: {type(exc).__name__}: {exc}"
            c["routing"]="vlm_failed"
    return {"vlm_calls":len(rank),"model":model_id,"input_token_ids":token_count,
            "api_cost_usd":0,"runtime_s":time.perf_counter()-t0,
            "note":"local input token IDs, not commercial image billing tokens"}


def stage5(candidates):
    events=[]
    for c in sorted(candidates,key=lambda x:x["time_s"]):
        raw=(c["vlm_output"] or "").strip()
        if c["routing"]!="vlm_local" or not raw.upper().startswith("ADDING:"):
            continue
        ingredient=raw.split(":",1)[1].strip()
        if not ingredient or ingredient.upper() in {"NONE","UNCERTAIN"} or "ingredient name" in ingredient.lower():
            continue
        event={"time_s":c["time_s"],"ingredient":ingredient,"source":"local_vlm_single_frame",
               "verified_release_start":False}
        # De-duplicate nearby predictions without deleting sub-second actions.
        if events and event["time_s"]-events[-1]["time_s"] < 1:
            if event["ingredient"]==events[-1]["ingredient"]:
                continue
        events.append(event)
    return events


def main():
    global FFMPEG, WEIGHTS, DEST, FRAMES_DIR
    args=argparse.ArgumentParser()
    args.add_argument("--no-vlm",action="store_true")
    args.add_argument("--video", type=Path, required=True)
    args.add_argument("--ffmpeg", default="ffmpeg")
    args.add_argument("--yolo-weights", type=Path, default=WEIGHTS)
    args.add_argument("--output", type=Path, default=DEST)
    opts=args.parse_args()
    FFMPEG, WEIGHTS, DEST = opts.ffmpeg, opts.yolo_weights, opts.output
    FRAMES_DIR = DEST.parent / "review_frames"
    DEST.parent.mkdir(parents=True, exist_ok=True)
    block=json.loads(REFERENCE.read_text(encoding="utf-8"))
    path=opts.video.resolve()
    if path.name != block["video"] or not path.is_file():
        raise FileNotFoundError(f"expected source video {block['video']}: {path}")
    start=time.perf_counter()
    frames=frames_at_4fps(path)
    candidates,cuts,kept=stage1(frames)
    print("STAGE1",len(frames),len(kept),len(cuts),len(candidates),flush=True)
    timings={"stage1_s":time.perf_counter()-start}
    stats=stage2_3(frames,candidates)
    print("STAGE2_3",stats,flush=True)
    timings.update(stats)
    vlm=stage4(frames,candidates,not opts.no_vlm)
    print("STAGE4",vlm,flush=True)
    events=stage5(candidates)
    gt=block["label_boundary_s"]
    predictions=[c["time_s"] for c in candidates]
    provisional={str(tol):match(gt,predictions,tol) for tol in (.5,1,3)}
    coarse_additions=block["coarse_additions"]
    coarse_times=[x["start_s"] for x in coarse_additions]
    coarse_candidate_match={str(tol):match(coarse_times,predictions,tol) for tol in (.5,1,3)}
    coarse_final_match={str(tol):match(coarse_times,[e["time_s"] for e in events],tol)
                        for tol in (.5,1,3)}
    result={"video":str(path),"design":{"fps":FPS,"no_audio":True,
        "captions_excluded_stage1_roi_xyxy_320x180":[26,12,275,165],
        "models":{"scene":"PySceneDetect ContentDetector","motion":"Farneback plus frame difference",
        "sharpness":"variance of Laplacian","hand":"MediaPipe Hands landmarks, not 100DOH contact",
        "objects":"YOLOv8n COCO","action":"S3D Kinetics400, not X3D or SlowFast",
        "tracking":"Ultralytics ByteTrack","vlm":"SmolVLM2-500M-Video-Instruct local"},
        "candidate_budget":CANDIDATES,"vlm_budget":VLM_BUDGET,
        "local_confidence_calibrated":False,"ingredient_release_gold_available":False},
        "stage1":{"input_frames":len(frames),"retained_frames":len(kept),
                  "retained_fraction":len(kept)/len(frames),"scene_cut_s":[i/FPS for i in cuts]},
        "candidates":candidates,"stage2_3":stats,"stage4":vlm,"events":events,
        "provisional_s1_label_match":provisional,
        "coarse_addition_segment_starts_not_release_gold":coarse_additions,
        "coarse_addition_candidate_match":coarse_candidate_match,
        "coarse_addition_final_match":coarse_final_match,
        "runtime_s":time.perf_counter()-start,
        "timings":timings}
    DEST.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")
    print("SAVED",DEST, "EVENTS",len(events),"R@1",provisional["1"]["recall"],flush=True)


if __name__=="__main__":
    main()
