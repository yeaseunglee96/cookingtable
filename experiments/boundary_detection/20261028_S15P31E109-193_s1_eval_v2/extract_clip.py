"""1 fps CLIP image embeddings (semantic, image-text pretrained) for every labeled AI100 clip.

Why: probe_repr.py showed ImageNet backbones barely know whether a second is cooking (AUC 0.62-0.66 on unseen videos).
CLIP was trained to align images with text, so "slicing vegetables" vs "reaching for a bowl" may be separable.
Frames: same 1 fps first-frame-per-second sampling and 224 letterbox as the Task128 extractor (s1_latency.decode_1fps),
so row i is the same second as the cached MobileNet features. Also stores zero-shot text similarities for a fixed prompt
list (written before looking at results). Model: openai/clip-vit-base-patch32 via transformers (public weights).
Output: data/clip/<clip>.npz with `emb` [n, 512] (L2-normalised), `zs` [n, prompts], `prompts`.
"""
import torch  # first: torch DLLs fail to load after sklearn/cv2 on this PC
import json
import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
PREV = HERE.parent / '20261028_S15P31E109-193_s1_context_f1'
sys.path.insert(0, str(PREV))
from extract_motion import AUDIT, video_path  # noqa: E402
from s1_latency import decode_1fps  # noqa: E402

MODEL = 'openai/clip-vit-base-patch32'
PROMPTS = ['a person cutting food with a knife', 'a person stirring food in a pan', 'a person pouring liquid into a bowl',
           'a person mixing ingredients in a bowl', 'a person frying food in a pan', 'a person adding seasoning to food',
           'a person reaching for an object on a kitchen counter', 'a person moving a bowl', 'a person holding a utensil',
           'a person wiping the kitchen counter', 'an empty kitchen counter', 'hands resting on the table', 'a plate of finished food']


def feat(o):
    """transformers 5 returns an output object; pooler_output is the projected (joint-space) embedding."""
    return o if torch.is_tensor(o) else o.pooler_output


def main():
    from transformers import CLIPModel, CLIPProcessor
    dev = 'cuda' if torch.cuda.is_available() else 'cpu'
    model = CLIPModel.from_pretrained(MODEL).to(dev).eval()
    proc = CLIPProcessor.from_pretrained(MODEL)
    with torch.no_grad():
        t = proc(text=PROMPTS, return_tensors='pt', padding=True).to(dev)
        txt = feat(model.get_text_features(**t))
        txt = (txt / txt.norm(dim=-1, keepdim=True)).cpu().numpy()
    audit = {a['clip_sha256']: a for a in json.loads(Path(AUDIT).read_text('utf-8-sig'))}
    clips = json.loads((PREV / 'data/context_labels.json').read_text('utf-8'))['clips']
    out_dir = HERE / 'data/clip'; out_dir.mkdir(parents=True, exist_ok=True)
    t0 = time.perf_counter()
    for c in clips:
        cid = c['clip_sha256']
        out = out_dir / f'{cid}.npz'
        if out.exists():
            continue
        with np.load(Path(r'C:\Users\rlead\Desktop\git\robotable_hj_workspace') / c['feature_npz'], allow_pickle=False) as z:
            n = len(z['timestamps_s'])
        frames = decode_1fps(video_path(cid, audit), 4)[:n]
        embs = []
        with torch.no_grad():
            for o in range(0, len(frames), 64):
                x = proc(images=list(frames[o:o + 64]), return_tensors='pt').to(dev)
                e = feat(model.get_image_features(**x))
                embs.append((e / e.norm(dim=-1, keepdim=True)).cpu().numpy())
        emb = np.concatenate(embs).astype(np.float32)
        assert len(emb) == n, (len(emb), n)
        np.savez_compressed(out, emb=emb, zs=(emb @ txt.T).astype(np.float32), prompts=np.array(PROMPTS))
        print(cid[:10], n, f'{time.perf_counter() - t0:.0f}s', flush=True)
    print('done', MODEL, f'{time.perf_counter() - t0:.0f}s')


if __name__ == '__main__':
    main()
