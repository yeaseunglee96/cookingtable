"""S15P31E109-375 22회차: 비디오 모델 V-JEPA 2(facebook/vjepa2-vitl-fpc64-256) 특징. 로컬 GPU, 모델 API 호출 없음.

1fps RGB 프레임을 16장(16초)씩 겹치지 않게 넣는다. 출력 토큰 2048 = 시간 8 × 공간 256 → 공간 평균으로 2초당 하나의 1024차원 특징.
초 단위로 펼쳐(2초 토큰을 두 초에 복사) emb/vjepa2_vitl/<영상>.npy 로 저장(L2 정규화). 마지막 남는 프레임은 끝 프레임으로 채운다.
실행: python vjepa_embed.py train|dev|locked
"""
import json
import sys
import time

import numpy as np
import torch
from PIL import Image

import lab

REPO = "facebook/vjepa2-vitl-fpc64-256"
OUT = lab.WORK / "emb" / "vjepa2_vitl"


def vids(split):
    if split == "train":
        return [json.loads(x)["clip_id"] for x in (lab.HERE / "train_manifest.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    return list(lab.dataset(split))


def main():
    from transformers import AutoModel, AutoVideoProcessor
    todo = [v for v in vids(sys.argv[1]) if not (OUT / f"{v}.npy").exists()]
    if not todo:
        print("all done"); return
    m = AutoModel.from_pretrained(REPO, torch_dtype=torch.float16).cuda().eval()
    proc = AutoVideoProcessor.from_pretrained(REPO)
    OUT.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    for v in todo:
        files = sorted((lab.WORK / "frames_1fps_640" / v).glob("*.jpg"))
        n = len(files)
        feats = []
        for s in range(0, n, 16):
            idx = [min(n - 1, s + k) for k in range(16)]
            fr = np.stack([np.asarray(Image.open(files[i]).convert("RGB")) for i in idx])[None]
            x = proc(fr, return_tensors="pt")["pixel_values_videos"].cuda().half()
            with torch.no_grad():
                o = m.get_vision_features(x)[0].float()  # [2048, 1024]
            t = o.reshape(8, -1, o.shape[-1]).mean(1)  # 2초당 하나
            feats.append(torch.nn.functional.normalize(t, dim=-1).repeat_interleave(2, 0).cpu().numpy())
        np.save(OUT / f"{v}.npy", np.concatenate(feats)[:n].astype(np.float32))
    print(len(todo), "videos", round(time.time() - t0), "s", file=sys.stderr)


if __name__ == "__main__":
    main()
