"""EK100 1초 프레임의 EG2 특징을 npy로 저장한다. 435 egemma_time.py와 같은 모델·판·FP32·배치 16·L2 정규화.
python embed_eg2.py --frames <프레임 폴더> --out <출력 폴더>"""
import argparse, json, pathlib, time

import numpy as np
import torch
from PIL import Image
from sentence_transformers import SentenceTransformer

MODEL, REV, BATCH = "google/embeddinggemma-2", "f9972ac22e696a105c482202646979e33e4b5a1e", 16
ap = argparse.ArgumentParser(); ap.add_argument("--frames", required=True); ap.add_argument("--out", required=True); a = ap.parse_args()
out = pathlib.Path(a.out); out.mkdir(parents=True, exist_ok=True)
t0 = time.monotonic()
m = SentenceTransformer(MODEL, revision=REV, device="cuda", model_kwargs={"torch_dtype": torch.float32}, config_kwargs={"audio_config": None})
info = dict(model=MODEL, revision=REV, gpu=torch.cuda.get_device_name(0), load_s=round(time.monotonic() - t0, 1), clips={})
for d in sorted(p for p in pathlib.Path(a.frames).iterdir() if p.is_dir()):
    files = sorted(d.glob("*.jpg")); t = time.monotonic(); parts = []
    for i in range(0, len(files), BATCH):
        ims = [Image.open(f).convert("RGB") for f in files[i:i + BATCH]]
        parts.append(m.encode([{"image": im} for im in ims], batch_size=BATCH, normalize_embeddings=True, convert_to_numpy=True))
    e = np.concatenate(parts).astype(np.float32); np.save(out / f"{d.name}.npy", e)
    info["clips"][d.name] = dict(frames=len(files), seconds=round(time.monotonic() - t, 2)); print(d.name, info["clips"][d.name], flush=True)
    (out / "_info.json").write_text(json.dumps(info, indent=1))
