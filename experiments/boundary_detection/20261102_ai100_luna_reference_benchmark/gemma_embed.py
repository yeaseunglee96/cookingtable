"""EmbeddingGemma-2 1fps 프레임 임베딩(로컬 GPU, 모델 API 호출 없음). 방법 1c(Gemma · KTS)의 입력.

저장소 기준(s1bench egemma.py, robotable_videotree.encoder.EmbeddingGemma2)과 같은 점: 768차원, 이미지 토큰 상한 280, FP32, 1fps.
다른 점(이 PC에 Robotable 패키지가 없어서): sentence-transformers로 직접 불러오고, 원본 해상도 대신 c0의 640px 1fps 프레임
(shared-data/ai100/frames_1fps_640, _done.json이 있는 클립만)을 넣는다. 이미지 토큰 280 상한 때문에 모델 안에서 다시 줄어든다.
출력: shared-data/ai100/emb/egemma2_280tok_640_1fps_fp32/<클립>.npy (L2 정규화, [n, 768])
실행: python gemma_embed.py [클립 ...]   (생략하면 split.json의 개발+시험 전부, 완료 표시가 생길 때까지 기다린다)
"""
import json
import os
import pathlib
import sys
import time

import numpy as np
import torch
from PIL import Image

HERE = pathlib.Path(__file__).resolve().parent
SHARED = pathlib.Path(os.environ.get("BENCH_SHARED", HERE.parents[3] / "shared-data"))
FRAMES = SHARED / "ai100" / "frames_1fps_640"
OUT = SHARED / "ai100" / "emb" / "egemma2_280tok_640_1fps_fp32"


def main():
    from sentence_transformers import SentenceTransformer
    sp = json.loads((HERE / "split.json").read_text(encoding="utf-8"))
    vids = sys.argv[1:] or sp["dev"] + sp["test"]
    OUT.mkdir(parents=True, exist_ok=True)
    m = SentenceTransformer("google/embeddinggemma-2", device="cuda", config_kwargs={"audio_config": None},
                            model_kwargs={"torch_dtype": torch.float32})
    log = OUT / "_log.jsonl"
    for v in vids:
        if (OUT / f"{v}.npy").exists():
            continue
        while not (FRAMES / v / "_done.json").exists():
            time.sleep(20)
        files = sorted((FRAMES / v).glob("*.jpg"))
        t0 = time.time()
        feats = []
        for i in range(0, len(files), 16):
            ims = [Image.open(f).convert("RGB") for f in files[i:i + 16]]
            feats.append(m.encode(ims, batch_size=16, normalize_embeddings=True, convert_to_numpy=True))
        e = np.concatenate(feats).astype(np.float32)
        np.save(OUT / f"{v}.npy", e)
        row = dict(video=v, frames=len(files), dim=int(e.shape[1]), seconds=round(time.time() - t0, 1))
        with log.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row) + "\n")
        print(row, flush=True)


if __name__ == "__main__":
    main()
