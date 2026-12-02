"""Compare DINOv3 ViT-B/16 with the existing CLIP/KTS steak-video baseline.

Run after the official gated Meta model is approved for this HF account.
Requires transformers >= 4.56 and a PyTorch environment with OpenCV.
Only the caption-excluded cooking crop is supplied to either encoder.
"""
import json
import sys
import time
from importlib.metadata import version
from pathlib import Path

ROOT = Path(__file__).resolve().parent
WORK = ROOT.parent / "work"
LOCAL_DEPS = WORK / "dinov3_pydeps"
if LOCAL_DEPS.exists():
    sys.path.insert(0, str(LOCAL_DEPS))

import cv2
import numpy as np
import torch
from PIL import Image
from packaging.version import Version

from boundary_eval import GT, kts, metrics

VIDEO = Path(r"C:\Users\SSAFY\SSAFY\S15P31E109\video\U84grB8u_-k.mp4")
MODEL_ID = "facebook/dinov3-vitb16-pretrain-lvd1689m"
TIMES = np.arange(3, 134)
BUDGETS = (12, 16, 20)


def cropped_frames():
    cap = cv2.VideoCapture(str(VIDEO))
    if not cap.isOpened():
        raise FileNotFoundError(VIDEO)
    images = []
    for t in TIMES:
        cap.set(cv2.CAP_PROP_POS_MSEC, int(t) * 1000)
        ok, frame = cap.read()
        if not ok:
            raise RuntimeError(f"Frame at {t}s unavailable")
        # Same crop as the previous CLIP test: right captions and bottom timer
        # are outside x=40:350, y=10:260.
        images.append(Image.fromarray(cv2.cvtColor(frame[10:260, 40:350],
                                                      cv2.COLOR_BGR2RGB)))
    cap.release()
    return images


def extract(images):
    if Version(version("transformers")) < Version("4.56.0"):
        raise RuntimeError("DINOv3 requires transformers >= 4.56.0; update this environment first")
    from transformers import AutoImageProcessor, AutoModel
    try:
        processor = AutoImageProcessor.from_pretrained(MODEL_ID)
        model = AutoModel.from_pretrained(MODEL_ID).eval()
    except Exception as exc:
        if "gated" in str(exc).lower() or "403" in str(exc):
            raise RuntimeError(
                "Official DINOv3 Base access is required at "
                "https://huggingface.co/facebook/dinov3-vitb16-pretrain-lvd1689m"
            ) from exc
        raise
    device = "cuda" if torch.cuda.is_available() else "cpu"
    model.to(device)
    if device == "cuda":
        torch.cuda.reset_peak_memory_stats()
        torch.cuda.synchronize()
    start = time.perf_counter()
    chunks = []
    for i in range(0, len(images), 4):
        x = processor(images=images[i:i+4], return_tensors="pt")
        x = {key: value.to(device) for key, value in x.items()}
        with torch.inference_mode():
            if device == "cuda":
                with torch.autocast("cuda", dtype=torch.float16):
                    output = model(**x)
            else:
                output = model(**x)
        vector = getattr(output, "pooler_output", None)
        if vector is None:
            vector = output.last_hidden_state[:, 0, :]
        vector = torch.nn.functional.normalize(vector.float(), dim=-1)
        chunks.append(vector.cpu().numpy())
    if device == "cuda":
        torch.cuda.synchronize()
    elapsed = time.perf_counter() - start
    peak_mb = (torch.cuda.max_memory_allocated() / 1024**2) if device == "cuda" else None
    return np.concatenate(chunks).astype(np.float64), device, elapsed, peak_mb


def main():
    if not VIDEO.exists():
        raise FileNotFoundError(VIDEO)
    clip_path = WORK / "clip_masked_1fps.npy"
    if not clip_path.exists():
        raise FileNotFoundError(clip_path)
    images = cropped_frames()
    dino, device, elapsed, peak_mb = extract(images)
    np.save(WORK / "dinov3_base_masked_1fps.npy", dino.astype(np.float32))
    clip = np.load(clip_path).astype(np.float64)
    assert len(dino) == len(clip) == len(TIMES)
    result = {
        "video": str(VIDEO), "models": ["openai/clip-vit-base-patch32", MODEL_ID],
        "input": "same 131 caption-excluded 1fps cooking crops, x=40:350 y=10:260, t=3..133s",
        "ground_truth_action_onsets_s": GT,
        "selection_used_ground_truth": False,
        "dino_device": device,
        "dino_feature_extraction_s_excluding_model_download_and_loading": round(elapsed, 3),
        "dino_peak_allocated_gpu_mb": round(peak_mb, 1) if peak_mb is not None else None,
        "comparison_note": "CLIP vectors reused from prior test. DINO runtime cannot be directly compared to prior CLIP script runtime. Candidate metrics measure timestamp proximity, not semantic action identity.",
        "conditions": {},
    }
    for budget in BUDGETS:
        condition = {}
        for name, features in [("clip", clip), ("dinov3_base", dino)]:
            pred = [int(TIMES[i]) for i in kts(features, budget)]
            condition[name] = {"candidates_s": pred,
                               "plus_minus_1_s": metrics(pred, 1),
                               "plus_minus_3_s": metrics(pred, 3)}
        result["conditions"][str(budget)] = condition
    target = ROOT / "dinov3_base_vs_clip_kts_results.json"
    target.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(target)
    for n, block in result["conditions"].items():
        print(n, {name: x["plus_minus_3_s"]["matched"] for name, x in block.items()})


if __name__ == "__main__":
    main()
