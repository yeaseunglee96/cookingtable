"""CLIP ViT-B/32 이미지 인코더 미세조정(제외한 요리의 영상은 학습에 쓰지 않음) 후 15편 특징 추출.

  python finetune.py --exclude 리조또            # outer fold: 리조또 제외 4개 요리로 학습
  python finetune.py --exclude 리조또,불고기     # inner fold

목표: 프레임 동작 상태 분류 + 두 프레임(0.5~2초 간격) 사이 경계 유무. 출력은 cache/ft/<태그>/<video_id>.npy (2fps, 512, L2 정규화).
"""
import argparse
import time

import numpy as np
import torch
import torch.nn as nn

from common import CACHE, STATES, sheet_boundaries, sheet_videos, state_track

FPS = 2.0
MEAN = torch.tensor([0.48145466, 0.4578275, 0.40821073]).view(1, 3, 1, 1)
STD = torch.tensor([0.26862954, 0.26130258, 0.27577711]).view(1, 3, 1, 1)


def tag_of(excluded):
    return "excl_" + "+".join(sorted(excluded)).replace(" ", "_")


def to_tensor(frames, dev, aug):
    x = torch.from_numpy(frames).to(dev).permute(0, 3, 1, 2).float() / 255
    if aug:
        b = x.shape[0]
        x = x * (1 + 0.2 * (torch.rand(b, 1, 1, 1, device=dev) - 0.5)) + 0.1 * (torch.rand(b, 1, 1, 1, device=dev) - 0.5)
        if torch.rand(1).item() < 0.5:
            x = x.flip(3)
        x = x.clamp(0, 1)
    return (x - MEAN.to(dev)) / STD.to(dev)


def main():
    from transformers import CLIPVisionModelWithProjection
    ap = argparse.ArgumentParser()
    ap.add_argument("--exclude", required=True)
    ap.add_argument("--steps", type=int, default=600)
    ap.add_argument("--unfreeze", type=int, default=4)
    ap.add_argument("--lr", type=float, default=2e-5)
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()
    excluded = a.exclude.split(",")
    out_dir = CACHE / "ft" / tag_of(excluded)
    vids = sheet_videos()
    if out_dir.exists() and len(list(out_dir.glob("*.npy"))) == len(vids):
        print("exists", out_dir); return
    torch.manual_seed(a.seed); np.random.seed(a.seed)
    dev = "cuda"
    model = CLIPVisionModelWithProjection.from_pretrained("openai/clip-vit-base-patch32").to(dev)
    for p in model.parameters():
        p.requires_grad = False
    layers = model.vision_model.encoder.layers
    train_params = []
    for mod in list(layers[-a.unfreeze:]) + [model.vision_model.post_layernorm, model.visual_projection]:
        for p in mod.parameters():
            p.requires_grad = True; train_params.append(p)
    head_s = nn.Linear(512, len(STATES)).to(dev)
    head_p = nn.Sequential(nn.Linear(512 * 3, 256), nn.GELU(), nn.Linear(256, 1)).to(dev)
    opt = torch.optim.AdamW([{"params": train_params, "lr": a.lr},
                             {"params": list(head_s.parameters()) + list(head_p.parameters()), "lr": 1e-3}], weight_decay=0.05)
    train = []
    for v in vids:
        if v["dish"] in excluded:
            continue
        fr = np.load(CACHE / "frames224" / f"{v['video_id']}.npy", mmap_mode="r")
        n = int(np.floor(v["duration_s"]))
        ys = state_track(v["rows"], n)
        t = np.arange(len(fr)) / FPS
        train.append({"fr": fr, "t": t, "ys": ys[np.clip(np.floor(t).astype(int), 0, n - 1)], "gt": np.array(sheet_boundaries(v["rows"]))})
    scaler = torch.amp.GradScaler()
    W, t0 = 32, time.time()
    for step in range(a.steps):
        model.train()
        batch_x, batch_s, pairs = [], [], []
        for b in range(2):
            d = train[np.random.randint(len(train))]
            s = np.random.randint(0, len(d["fr"]) - W)
            batch_x.append(np.asarray(d["fr"][s:s + W])); batch_s.append(d["ys"][s:s + W])
            for gap in (1, 2, 3, 4):
                for i in range(W - gap):
                    ta, tb = d["t"][s + i], d["t"][s + i + gap]
                    lab = float(np.any((d["gt"] > ta) & (d["gt"] <= tb)))
                    pairs.append((b * W + i, b * W + i + gap, lab))
        x = to_tensor(np.concatenate(batch_x), dev, aug=True)
        ys = torch.tensor(np.concatenate(batch_s), device=dev)
        with torch.autocast("cuda", dtype=torch.float16):
            e = model(pixel_values=x).image_embeds
        e = nn.functional.normalize(e.float(), dim=-1)
        ia, ib, lab = (torch.tensor(c, device=dev) for c in zip(*pairs))
        pa, pb = e[ia], e[ib]
        logit = head_p(torch.cat([pa, pb, (pa - pb).abs()], 1)).squeeze(-1)
        lp = nn.functional.binary_cross_entropy_with_logits(logit, lab.float(), pos_weight=torch.tensor(3.0, device=dev))
        ls = nn.functional.cross_entropy(head_s(e * 10), ys)
        loss = lp + ls
        opt.zero_grad()
        scaler.scale(loss).backward()
        scaler.step(opt); scaler.update()
        if step % 100 == 0:
            print(f"step {step} loss {loss.item():.3f} pair {lp.item():.3f} state {ls.item():.3f} {time.time() - t0:.0f}s", flush=True)
    model.eval()
    out_dir.mkdir(parents=True, exist_ok=True)
    with torch.no_grad():
        for v in vids:
            fr = np.load(CACHE / "frames224" / f"{v['video_id']}.npy", mmap_mode="r")
            embs = []
            for i in range(0, len(fr), 128):
                with torch.autocast("cuda", dtype=torch.float16):
                    embs.append(model(pixel_values=to_tensor(np.asarray(fr[i:i + 128]), dev, aug=False)).image_embeds.float().cpu())
            e = nn.functional.normalize(torch.cat(embs), dim=-1).numpy()
            np.save(out_dir / f"{v['video_id']}.npy", e.astype(np.float32))
    print("saved", out_dir, f"{time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
