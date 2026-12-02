"""Measure CLIP visual-feature latency under the DINO pilot's GPU settings."""
import json
import time
from pathlib import Path

import cv2
import numpy as np
import torch
from PIL import Image
from transformers import CLIPModel, CLIPProcessor

VIDEO = Path(r"C:\Users\SSAFY\SSAFY\S15P31E109\video\U84grB8u_-k.mp4")
OUT = Path(__file__).parent


def main():
    cap = cv2.VideoCapture(str(VIDEO))
    images = []
    for t in range(3, 134):
        cap.set(cv2.CAP_PROP_POS_MSEC, t*1000)
        ok, frame = cap.read()
        if not ok:
            raise RuntimeError(t)
        images.append(Image.fromarray(cv2.cvtColor(frame[10:260, 40:350], cv2.COLOR_BGR2RGB)))
    cap.release()
    model_id = "openai/clip-vit-base-patch32"
    processor = CLIPProcessor.from_pretrained(model_id, local_files_only=True)
    model = CLIPModel.from_pretrained(model_id, local_files_only=True).eval().to("cuda")
    torch.cuda.reset_peak_memory_stats()
    torch.cuda.synchronize()
    start = time.perf_counter()
    chunks = []
    for i in range(0, len(images), 4):
        inputs = processor(images=images[i:i+4], return_tensors="pt")
        inputs = {key: value.to("cuda") for key, value in inputs.items()}
        with torch.inference_mode(), torch.autocast("cuda", dtype=torch.float16):
            feature = model.get_image_features(**inputs)
        if hasattr(feature, "pooler_output"):
            feature = feature.pooler_output
        feature = torch.nn.functional.normalize(feature.float(), dim=-1)
        chunks.append(feature.cpu().numpy())
    torch.cuda.synchronize()
    elapsed = time.perf_counter()-start
    fresh = np.concatenate(chunks)
    cached = np.load(OUT / "clip_masked_1fps.npy")
    cos = np.sum(fresh*cached, axis=1)/(np.linalg.norm(fresh, axis=1)*np.linalg.norm(cached, axis=1))
    result = {"clip_feature_extraction_s_excluding_model_loading": round(elapsed, 3),
              "clip_peak_allocated_gpu_mb": round(torch.cuda.max_memory_allocated()/1024**2, 1),
              "fresh_vs_cached_cosine_min": float(np.min(cos)),
              "fresh_vs_cached_cosine_mean": float(np.mean(cos)),
              "batch_size": 4, "amp": "float16", "frames": len(images)}
    (OUT / "clip_gpu_runtime_check.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(result)


if __name__ == "__main__":
    main()
