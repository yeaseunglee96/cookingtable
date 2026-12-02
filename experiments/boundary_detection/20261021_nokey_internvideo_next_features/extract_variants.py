"""Pre-pooling InternVideo-Next variants for the 13 spreadsheet videos (one forward pass each).

    Robotable/.venv-gpu python extract_variants.py --run 20261022_ivn_variants_v1 --videos-from 20261021_ivn_sheets13_v1

Same model, loader, decoding and per-second centred 16-frame window as extract.py (imported, not
copied). Forward hooks read the residual stream after transformer blocks 8/12/16/20/24 of 24.
Per second t (centre frame = window position 8, i.e. the frame at t):
  layer{L}     mean of the centre frame's 256 patch tokens after block L (L=24 equals extract.py `centre`)
  grid2/grid4  last-layer centre-frame tokens average-pooled to 2x2 / 4x4 regions (4x1024 / 16x1024)
  pchg{L}_mean, pchg{L}_top   per-patch cosine between window positions 4 and 12 (t-1 s and t+1 s)
               after block L (L=12, 24); score = 1 - mean cosine over all 256 patches, and over the
               most-changed quarter (64 patches). Scalar change scores, no pooling before comparison.
  pooled       the model's own attention-pooling head (clip_projector) on the last-layer tokens: 768-d
No labels are read. No API calls.
"""
import argparse
import json
import time
from pathlib import Path

import numpy as np
import torch

import extract as X

LAYERS = [8, 12, 16, 20, 24]
PCHG_LAYERS = [12, 24]


@torch.inference_mode()
def variants(model, frames, n1, batch=4):
    n = len(frames)
    grab = {}
    hooks = [model.model.blocks[L - 1].register_forward_hook(lambda m, i, o, L=L: grab.__setitem__(L, o))
             for L in LAYERS]
    cls = model.model.cls_token_num
    out = {f'layer{L}': np.zeros((n1, 1024), np.float32) for L in LAYERS}
    out.update(grid2=np.zeros((n1, 4, 1024), np.float16), grid4=np.zeros((n1, 16, 1024), np.float16),
               pooled=np.zeros((n1, 768), np.float32))
    for L in PCHG_LAYERS:
        out[f'pchg{L}_mean'] = np.zeros(n1, np.float32)
        out[f'pchg{L}_top'] = np.zeros(n1, np.float32)
    try:
        for b in range(0, n1, batch):
            ts = list(range(b, min(b + batch, n1)))
            idx = np.clip(np.array([[4 * t - 8 + j for j in range(X.WIN)] for t in ts]), 0, n - 1)
            x = ((frames[idx].astype(np.float32) / 255. - X.MEAN) / X.STD).transpose(0, 4, 1, 2, 3)
            model.extract_features(torch.from_numpy(np.ascontiguousarray(x)).cuda().half())
            B = len(ts)
            for L in LAYERS:
                tok = grab[L][:, cls:].float().reshape(B, X.WIN, 16, 16, 1024)  # frames x 16x16 patches
                out[f'layer{L}'][b:b + B] = tok[:, 8].mean((1, 2)).cpu().numpy()
                if L in PCHG_LAYERS:
                    cos = torch.nn.functional.cosine_similarity(tok[:, 4], tok[:, 12], dim=-1).reshape(B, -1)  # 256 patches
                    out[f'pchg{L}_mean'][b:b + B] = (1 - cos.mean(1)).cpu().numpy()
                    out[f'pchg{L}_top'][b:b + B] = (1 - cos.sort(1).values[:, :64].mean(1)).cpu().numpy()
                if L == 24:
                    c = tok[:, 8].permute(0, 3, 1, 2)  # B,1024,16,16
                    out['grid2'][b:b + B] = torch.nn.functional.avg_pool2d(c, 8).flatten(2).transpose(1, 2).cpu().numpy()
                    out['grid4'][b:b + B] = torch.nn.functional.avg_pool2d(c, 4).flatten(2).transpose(1, 2).cpu().numpy()
                    out['pooled'][b:b + B] = model.model.clip_projector(grab[24]).float().cpu().numpy()
    finally:
        for h in hooks:
            h.remove()
    return out


def main(args):
    import csv
    out = X.HERE / 'runs' / args.run
    (out / 'features').mkdir(parents=True, exist_ok=True)
    vids = set(json.loads((X.HERE / 'runs' / args.videos_from / 'receipts.json').read_text(encoding='utf-8')))
    model, path = X.load_model()
    with (X.ROOT / 'Dataset/manifest.csv').open(encoding='utf-8', newline='') as f:
        rows = [r for r in csv.DictReader(f) if r['video_id'] in vids]
    rp = out / 'receipts.json'
    receipts = json.loads(rp.read_text(encoding='utf-8')) if rp.exists() else {}
    for r in rows:
        vid = r['video_id']
        dest = out / 'features' / f'{vid}.ivn_large_variants_1fps.npz'
        if dest.exists():
            continue
        t0 = time.perf_counter()
        with np.load(X.GEMMA / f'{vid}.egemma2_280tok_full_1fps_fp32.npz') as g:
            n1 = len(g['frames'])
        frames = X.decode(X.ROOT / r['path'], int(r['width']), int(r['height']))
        v = variants(model, frames, n1)
        np.savez_compressed(dest, timestamps=np.arange(n1, dtype=np.float32), **v)
        receipts[vid] = dict(path=dest.relative_to(X.ROOT).as_posix(), sha256=X.sha(dest), video_oid=r['oid'], seconds_1fps=n1,
                             extract_seconds=round(time.perf_counter() - t0, 1))
        rp.write_text(json.dumps(receipts, ensure_ascii=False, indent=1), encoding='utf-8')
        print(json.dumps({vid: receipts[vid]}), flush=True)
    (out / 'extract_protocol.json').write_text(json.dumps(dict(
        model=X.MODEL_ID, revision=X.REVISION, code_sha256=X.sha(__file__), base_extract_sha256=X.sha(X.HERE / 'extract.py'),
        layers=LAYERS, patch_change_layers=PCHG_LAYERS, patch_change='1 - cosine per patch between window positions 4 and 12 (t-1 s, t+1 s); mean over 256 patches and over the 64 most-changed',
        grids='last layer, centre frame, avg-pooled 2x2 and 4x4 regions', pooled='model clip_projector (attention pooling, 768-d) on last-layer tokens incl. cls',
        videos_from=args.videos_from, paid_model_calls=0), indent=1), encoding='utf-8')


if __name__ == '__main__':
    p = argparse.ArgumentParser(); p.add_argument('--run', required=True); p.add_argument('--videos-from', required=True)
    main(p.parse_args())
