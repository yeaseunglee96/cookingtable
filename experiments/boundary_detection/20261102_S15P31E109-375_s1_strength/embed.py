"""S15P31E109-375: 1fps 프레임 임베딩(로컬 GPU, 모델 API 호출 없음). 개발·잠금 전체를 미리 뽑는다(점수 계산 없음).

모델 이름: open_clip '<arch>/<pretrained>' · 'dinov2_vitb14' 같은 torch.hub DINOv2 · 'hf:<repo>' (transformers AutoModel 이미지 인코더)
--nocrop: 가운데 자르기 대신 전체 화면을 정사각형으로 채워(가장자리 덧댐) 넣는다.
출력: local-data/ek100_work/emb/<이름>/<영상>.npy  (L2 정규화)
"""
import argparse
import pathlib
import sys
import time

import numpy as np
import torch
from PIL import Image

import lab


def pad_square(im):
    w, h = im.size
    s = max(w, h)
    out = Image.new("RGB", (s, s), (0, 0, 0))
    out.paste(im, ((s - w) // 2, (s - h) // 2))
    return out


def load(name):
    if name.startswith("dinov2") or name.startswith("dinov3"):
        import torchvision.transforms as T
        m = torch.hub.load("facebookresearch/dinov2", name).cuda().eval()
        pre = T.Compose([T.Resize(224, interpolation=T.InterpolationMode.BICUBIC), T.CenterCrop(224), T.ToTensor(),
                         T.Normalize((0.485, 0.456, 0.406), (0.229, 0.224, 0.225))])
        return (lambda x: m(x)), pre
    if name.startswith("hf:"):
        from transformers import AutoImageProcessor, AutoModel
        repo = name[3:]
        proc = AutoImageProcessor.from_pretrained(repo)
        m = AutoModel.from_pretrained(repo, torch_dtype=torch.float16).cuda().eval()

        def enc(x):
            o = m.get_image_features(pixel_values=x) if hasattr(m, "get_image_features") else m(pixel_values=x).pooler_output
            return o
        pre = lambda im: proc(images=im, return_tensors="pt")["pixel_values"][0].half()  # noqa: E731
        return enc, pre
    import open_clip
    arch, pt = name.split("/")
    m, _, pre = open_clip.create_model_and_transforms(arch, pretrained=pt, device="cuda")
    return m.eval().encode_image, pre


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--nocrop", action="store_true")
    ap.add_argument("--bs", type=int, default=64)
    ap.add_argument("--handcrop", action="store_true", help="1인칭 손 작업 영역(가로 20~80%, 세로 35~100%)만 잘라 넣는다")
    ap.add_argument("--train", action="store_true", help="학습 구간(train_manifest.jsonl)만 뽑는다")
    a = ap.parse_args()
    if a.train:
        import json as _j
        vids = [_j.loads(x)["clip_id"] for x in (lab.HERE / "train_manifest.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    else:
        vids = list(lab.dataset("dev")) + list(lab.dataset("locked"))
    tag = a.model.replace("/", "_").replace(":", "_") + ("_nocrop" if a.nocrop else "") + ("_hand" if a.handcrop else "")
    out = lab.WORK / "emb" / tag
    out.mkdir(parents=True, exist_ok=True)
    todo = [v for v in vids if not (out / f"{v}.npy").exists()]
    if not todo:
        print("all done", tag); return
    enc, pre = load(a.model)
    t0 = time.time()
    for v in todo:
        files = sorted((lab.WORK / "frames_1fps_640" / v).glob("*.jpg"))
        feats = []
        with torch.no_grad(), torch.autocast("cuda"):
            for i in range(0, len(files), a.bs):
                ims = [Image.open(f).convert("RGB") for f in files[i:i + a.bs]]
                if a.handcrop:
                    ims = [im.crop((int(im.width * .2), int(im.height * .35), int(im.width * .8), im.height)) for im in ims]
                if a.nocrop:
                    ims = [pad_square(im) for im in ims]
                x = torch.stack([pre(im) for im in ims]).cuda()
                f = enc(x).float()
                feats.append(torch.nn.functional.normalize(f, dim=-1).cpu().numpy())
        np.save(out / f"{v}.npy", np.concatenate(feats).astype(np.float32))
    print(tag, len(todo), "videos", round(time.time() - t0), "s", file=sys.stderr)


if __name__ == "__main__":
    main()
