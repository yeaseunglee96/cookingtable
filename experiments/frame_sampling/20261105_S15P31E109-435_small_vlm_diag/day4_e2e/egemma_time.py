"""EG2(google/embeddinggemma-2) 1초 임베딩 시간을 GPU에서 잰다 (S15P31E109-480). 400 embed.py와 같은 모델·판·FP32·배치 16·L2 정규화.

  python egemma_time.py --frames <1초 프레임 폴더> --ref <기존 npy 폴더> --out egemma_time.json

클립마다: 모델 로딩 제외 임베딩 시간(CUDA 동기화), 프레임 수, 프레임당 초. --ref에 같은 클립 npy가 있으면 코사인 최소값으로 같은 결과인지 확인한다.
"""
import argparse, json, pathlib, time

import numpy as np

MODEL = "google/embeddinggemma-2"
REVISION = "f9972ac22e696a105c482202646979e33e4b5a1e"
BATCH = 16


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--frames", required=True)
    ap.add_argument("--ref", default=None)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    import torch
    from PIL import Image
    from sentence_transformers import SentenceTransformer
    t0 = time.monotonic()
    m = SentenceTransformer(MODEL, revision=REVISION, device="cuda", model_kwargs={"torch_dtype": torch.float32}, config_kwargs={"audio_config": None})
    load_s = time.monotonic() - t0
    res = dict(model=MODEL, revision=REVISION, gpu=torch.cuda.get_device_name(0), load_s=round(load_s, 1), clips={})
    # 예열
    ims = [Image.open(p).convert("RGB") for p in sorted(pathlib.Path(a.frames).glob("*/*.jpg"))[:BATCH]]
    m.encode([{"image": im} for im in ims], batch_size=BATCH, normalize_embeddings=True, convert_to_numpy=True)
    for d in sorted(pathlib.Path(a.frames).iterdir()):
        files = sorted(d.glob("*.jpg"))
        if not files:
            continue
        torch.cuda.synchronize(); t = time.monotonic()
        out = []
        for i in range(0, len(files), BATCH):
            ims = [Image.open(f).convert("RGB") for f in files[i:i + BATCH]]
            out.append(m.encode([{"image": im} for im in ims], batch_size=BATCH, normalize_embeddings=True, convert_to_numpy=True))
        torch.cuda.synchronize(); s = time.monotonic() - t
        emb = np.concatenate(out).astype(np.float32)
        row = dict(frames=len(files), seconds=round(s, 2), s_per_frame=round(s / len(files), 4), sec_per_10min_video=round(s / len(files) * 600, 1))
        if a.ref and (pathlib.Path(a.ref) / f"{d.name}.npy").exists():
            r = np.load(pathlib.Path(a.ref) / f"{d.name}.npy")
            k = min(len(r), len(emb))
            row["cos_min_vs_ref"] = round(float((r[:k] * emb[:k]).sum(1).min()), 4)
            row["ref_frames"] = len(r)
        res["clips"][d.name] = row
        print(d.name, json.dumps(row), flush=True)
    tf = sum(r["frames"] for r in res["clips"].values()); ts = sum(r["seconds"] for r in res["clips"].values())
    res["total"] = dict(frames=tf, seconds=round(ts, 1), s_per_frame=round(ts / tf, 4), sec_per_10min_video=round(ts / tf * 600, 1))
    pathlib.Path(a.out).write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print("total", json.dumps(res["total"]), flush=True)


if __name__ == "__main__":
    main()
