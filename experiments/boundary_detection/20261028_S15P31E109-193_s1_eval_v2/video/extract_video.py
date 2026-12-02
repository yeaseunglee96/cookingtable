"""Per-second short-clip video features (Kinetics-400 pretrained torchvision S3D and R(2+1)D-18) for every AI100 clip.

Why: probe_repr.py showed single-frame representations barely know whether a second is cooking (AUC 0.60-0.66) while
4 fps motion statistics reach 0.71. A clip encoder sees motion and appearance together.
Frames: ffmpeg fps=8 on the same Task128 224 letterbox (scale decrease + pad) as s1_latency.decode_1fps. Row i (the 1 fps
sample at second i) uses the 16 frames 8i-8 .. 8i+7, i.e. times [i-1, i+1), edge frames repeated at clip ends; rows are
cut to the cached feature length so row i is the same second as the MobileNet / motion / CLIP features.
  s3d    224 letterbox, 16 frames, pooled 1024-D (before the 1x1x1 conv classifier) + 400 Kinetics logits
  r21d   the same frames resized to 112, 16 frames, pooled 512-D (before fc) + 400 logits
COOK lists the Kinetics classes about food preparation, fixed before looking at any result.
Output: data/<clip>.npz with s3d, s3d_logits, r21d, r21d_logits (float16).
"""
import torch  # first: torch DLLs fail to load after sklearn/cv2 on this PC
import json
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
V2 = HERE.parent
PREV = V2.parent / '20261028_S15P31E109-193_s1_context_f1'
sys.path.insert(0, str(PREV))
from extract_motion import AUDIT, video_path  # noqa: E402

WS = Path(r'C:\Users\rlead\Desktop\git\robotable_hj_workspace')
FPS, T = 8, 16
VF = f"setpts=PTS-STARTPTS,fps={FPS},scale=224:224:force_original_aspect_ratio=decrease,pad=224:224:(ow-iw)/2:(oh-ih)/2"
MEAN = torch.tensor([0.43216, 0.394666, 0.37645]).view(1, 3, 1, 1, 1)
STD = torch.tensor([0.22803, 0.22145, 0.216989]).view(1, 3, 1, 1, 1)
COOK = ['baking cookies', 'barbequing', 'breading or breadcrumbing', 'cooking chicken', 'cooking egg', 'cooking on campfire',
        'cooking sausages', 'cutting pineapple', 'cutting watermelon', 'flipping pancake', 'frying vegetables', 'grinding meat',
        'making a cake', 'making a sandwich', 'making pizza', 'making sushi', 'making tea', 'peeling apples', 'peeling potatoes',
        'scrambling eggs', 'tasting food', 'tossing salad', 'washing dishes']


def decode(path, threads=4):
    cmd = ['ffmpeg', '-v', 'error', '-nostdin', '-threads', str(threads), '-i', str(path), '-an', '-vf', VF,
           '-f', 'rawvideo', '-pix_fmt', 'rgb24', 'pipe:1']
    raw = subprocess.run(cmd, capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(-1, 224, 224, 3)


class Encoders:
    def __init__(self, dev, names=('s3d', 'r21d')):
        from torchvision.models.video import R2Plus1D_18_Weights, S3D_Weights, r2plus1d_18, s3d
        self.dev, self.nets = dev, {}
        if 's3d' in names:
            self.nets['s3d'] = s3d(weights=S3D_Weights.KINETICS400_V1).eval().to(dev)
        if 'r21d' in names:
            self.nets['r21d'] = r2plus1d_18(weights=R2Plus1D_18_Weights.KINETICS400_V1).eval().to(dev)
        self.categories = S3D_Weights.KINETICS400_V1.meta['categories']

    @torch.no_grad()
    def __call__(self, x):
        """x: uint8 [B, T, 224, 224, 3] -> {name: (pooled, logits)}"""
        x = torch.from_numpy(x).to(self.dev).permute(0, 4, 1, 2, 3).float().div_(255)
        x = (x - MEAN.to(self.dev)) / STD.to(self.dev)
        out = {}
        with torch.autocast('cuda', enabled=self.dev == 'cuda'):
            if 's3d' in self.nets:
                m = self.nets['s3d']
                h = m.avgpool(m.features(x))
                out['s3d'] = (h.mean((2, 3, 4)).float(), m.classifier(h).mean((2, 3, 4)).float())
            if 'r21d' in self.nets:
                m = self.nets['r21d']
                xs = torch.nn.functional.interpolate(x.flatten(1, 2), size=(112, 112), mode='bilinear', antialias=True,
                                                     align_corners=False).view(x.shape[0], 3, T, 112, 112)
                h = m.avgpool(m.layer4(m.layer3(m.layer2(m.layer1(m.stem(xs)))))).flatten(1)
                out['r21d'] = (h.float(), m.fc(h).float())
        return out


def windows(frames, n):
    idx = np.clip(np.arange(n)[:, None] * FPS + np.arange(-T // 2, T // 2)[None], 0, len(frames) - 1)
    return idx  # [n, T] frame indices


def encode(enc, frames, n, batch=16):
    idx = windows(frames, n)
    res = {}
    for o in range(0, n, batch):
        for k, (p, lg) in enc(frames[idx[o:o + batch]]).items():
            res.setdefault(k, ([], []))
            res[k][0].append(p.cpu().numpy()); res[k][1].append(lg.cpu().numpy())
    return {k: (np.concatenate(a), np.concatenate(b)) for k, (a, b) in res.items()}


def main():
    dev = 'cuda' if torch.cuda.is_available() else 'cpu'
    enc = Encoders(dev)
    assert all(c in enc.categories for c in COOK)
    audit = {a['clip_sha256']: a for a in json.loads(Path(AUDIT).read_text('utf-8-sig'))}
    clips = json.loads((PREV / 'data/context_labels.json').read_text('utf-8'))['clips']
    out_dir = HERE / 'data'; out_dir.mkdir(parents=True, exist_ok=True)
    t0 = time.perf_counter()
    for c in clips:
        cid = c['clip_sha256']
        out = out_dir / f'{cid}.npz'
        if out.exists():
            continue
        with np.load(WS / c['feature_npz'], allow_pickle=False) as z:
            n = len(z['timestamps_s'])
        frames = decode(video_path(cid, audit))
        # frame 8i should exist for the 1 fps sample of second i; the fps filter can drop the tail (<1 s, last window
        # repeats its edge frame), a larger shortfall would mean misalignment
        assert len(frames) >= FPS * (n - 2) + 1, (len(frames), n)
        r = encode(enc, frames, n)
        np.savez_compressed(out, **{k: v[0].astype(np.float16) for k, v in r.items()},
                            **{f'{k}_logits': v[1].astype(np.float16) for k, v in r.items()}, n_frames8=len(frames), tail_short8=max(0, FPS * (n - 1) + 1 - len(frames)))
        print(cid[:10], n, len(frames), f'{time.perf_counter() - t0:.0f}s', flush=True)
    print('done', f'{time.perf_counter() - t0:.0f}s')


if __name__ == '__main__':
    main()
