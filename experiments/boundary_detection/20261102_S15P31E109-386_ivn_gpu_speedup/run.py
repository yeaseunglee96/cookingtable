"""Same-result GPU speedups for InternVideo-Next feature extraction (S15P31E109-386, local weights, no API calls).

    python run.py extract --run <id> [--sdpa] [--gpu-prep] [--nvdec] [--batch 4] [--pipeline] [--videos sha256-03c4 ...]
    python run.py frames --videos sha256-7146 ...      # software vs NVDEC decode, frame by frame
    python run.py compare --run <id>                    # features and candidates vs the stored 20261021_ivn_large_v1
    python run.py f1 --run <id>                         # pooled Dataset F1 of the same candidate rule, stored vs new

The model, sampling and windows are those of ../20261021_nokey_internvideo_next_features/extract.py, imported
unchanged (load_model, decode, SIZE/WIN/MEAN/STD). Each flag swaps one step for a GPU-friendlier one:
  --sdpa      attention via torch scaled_dot_product_attention instead of the naive q@k^T softmax (same scale,
              same q/k norm); fp16 kernels differ, so outputs are not bit-identical and compare reports the gap.
  --gpu-prep  upload the uint8 frames once and gather/normalise windows on the GPU in fp32, then cast to fp16,
              instead of building a float32 (B,C,T,H,W) array on the CPU per batch.
  --nvdec     ffmpeg -hwaccel cuda decoding; fps/scale/crop are unchanged CPU filters after download.
  --pipeline  decode the next video in a thread while the GPU encodes the current one.
  --sdpa-backend auto|efficient|cudnn  pin the SDPA kernel (FlashAttention has no kernel in this torch build).
Stage times are wall-clock time.perf_counter() with torch.cuda.synchronize() at each GPU stage boundary.
"""
import argparse
import csv
import hashlib
import json
import platform
import subprocess
import sys
import contextlib
import threading
import time
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
IVN = ROOT / 'experiments/boundary_detection/20261021_nokey_internvideo_next_features'
sys.path.insert(0, str(IVN))
import extract as X  # noqa: E402  the original extractor, unchanged

STORED = IVN / 'runs/20261021_ivn_large_v1'


def sha(p):
    h = hashlib.sha256()
    with Path(p).open('rb') as f:
        for b in iter(lambda: f.read(8 << 20), b''):
            h.update(b)
    return h.hexdigest()


def git_head():
    return subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=ROOT, capture_output=True, text=True).stdout.strip()


def use_sdpa(model):
    """Replace Attention._naive_attn with SDPA on every block (same qkv, q/k norm, scale and projection)."""
    def attn(self, x):
        B, N, C = x.shape
        q, k, v = self.qkv(x).reshape(B, N, 3, self.num_heads, C // self.num_heads).permute(2, 0, 3, 1, 4).unbind(0)
        if self.qk_normalization:
            B_, H_, N_, D_ = q.shape
            q = self.q_norm(q.transpose(1, 2).flatten(-2, -1)).view(B_, N_, H_, D_).transpose(1, 2)
            k = self.k_norm(k.transpose(1, 2).flatten(-2, -1)).view(B_, N_, H_, D_).transpose(1, 2)
        x = F.scaled_dot_product_attention(q, k, v, scale=self.scale).transpose(1, 2).reshape(B, N, C)
        return self.proj_drop(self.proj(x))
    n = 0
    for blk in model.model.blocks:
        a = blk.attn
        assert not a.use_flash_attn
        a._naive_attn = attn.__get__(a)
        n += 1
    return n


def decode(video, width, height, nvdec):
    if not nvdec:
        return X.decode(video, width, height)
    # Same filters and output as X.decode; only the decoder runs on the GPU (frames downloaded before fps/scale).
    S = X.SIZE
    scale = f'scale=-2:{S}' if width >= height else f'scale={S}:-2'
    w, h = (round(width * S / height / 2) * 2, S) if width >= height else (S, round(height * S / width / 2) * 2)
    cmd = ['ffmpeg', '-hide_banner', '-loglevel', 'error', '-hwaccel', 'cuda', '-i', str(video), '-an', '-sn',
           '-vf', f'fps=4,{scale}:flags=bilinear', '-f', 'rawvideo', '-pix_fmt', 'rgb24', 'pipe:1']
    raw = subprocess.run(cmd, capture_output=True, check=True).stdout
    frames = np.frombuffer(raw, np.uint8).reshape(-1, h, w, 3)
    top, left = (h - S) // 2, (w - S) // 2
    return frames[:, top:top + S, left:left + S]


@torch.inference_mode()
def features(model, frames, n1, batch, gpu_prep):
    """X.features with stage timing; gpu_prep moves window gather + normalisation to the GPU."""
    n, W = len(frames), X.WIN
    centre = np.zeros((n1, 1024), np.float32)
    clip = np.zeros((n1, 1024), np.float32)
    t = dict(prep=0.0, h2d=0.0, forward=0.0, d2h=0.0)
    if gpu_prep:
        s = time.perf_counter()
        g = torch.from_numpy(np.ascontiguousarray(frames)).cuda()
        mean = torch.tensor(X.MEAN, device='cuda')
        std = torch.tensor(X.STD, device='cuda')
        torch.cuda.synchronize(); t['h2d'] += time.perf_counter() - s
    for b in range(0, n1, batch):
        ts = list(range(b, min(b + batch, n1)))
        idx = np.clip(np.array([[4 * s - 8 + j for j in range(W)] for s in ts]), 0, n - 1)
        s = time.perf_counter()
        if gpu_prep:
            x = ((g[torch.from_numpy(idx).cuda()].float() / 255. - mean) / std).permute(0, 4, 1, 2, 3).contiguous().half()
            torch.cuda.synchronize(); t['prep'] += time.perf_counter() - s
        else:
            xc = np.ascontiguousarray(((frames[idx].astype(np.float32) / 255. - X.MEAN) / X.STD).transpose(0, 4, 1, 2, 3))
            t['prep'] += time.perf_counter() - s
            s = time.perf_counter()
            x = torch.from_numpy(xc).cuda().half()
            torch.cuda.synchronize(); t['h2d'] += time.perf_counter() - s
        s = time.perf_counter()
        tok = model.extract_features(x).float().reshape(len(ts), W, -1, 1024)
        c, k = tok[:, 8].mean(1), tok.mean((1, 2))
        torch.cuda.synchronize(); t['forward'] += time.perf_counter() - s
        s = time.perf_counter()
        centre[b:b + len(ts)] = c.cpu().numpy()
        clip[b:b + len(ts)] = k.cpu().numpy()
        t['d2h'] += time.perf_counter() - s
    return centre, clip, t


def manifest_rows(videos):
    stored = json.loads((STORED / 'receipts.json').read_text(encoding='utf-8'))
    with (ROOT / 'Dataset/manifest.csv').open(encoding='utf-8', newline='') as f:
        rows = [r for r in csv.DictReader(f) if r['video_id'] in stored]
    if videos:
        rows = [r for r in rows if any(r['video_id'].startswith(v) for v in videos)]
    return rows, stored


def extract(args):
    out = HERE / 'runs' / args.run
    (out / 'features').mkdir(parents=True, exist_ok=True)
    rows, stored = manifest_rows(args.videos)
    t0 = time.perf_counter()
    model, path = X.load_model()
    n_sdpa = use_sdpa(model) if args.sdpa else 0
    torch.cuda.synchronize()
    load_s = time.perf_counter() - t0
    if args.sdpa_backend != 'auto':
        from torch.nn.attention import SDPBackend, sdpa_kernel
        backend = {'efficient': SDPBackend.EFFICIENT_ATTENTION, 'cudnn': SDPBackend.CUDNN_ATTENTION}[args.sdpa_backend]
        kernel = sdpa_kernel([backend])
    else:
        kernel = contextlib.nullcontext()
    kernel.__enter__()  # held for the whole run
    with torch.inference_mode():  # one warm-up batch so kernel selection is not billed to the first video
        model.extract_features(torch.zeros(args.batch, 3, X.WIN, X.SIZE, X.SIZE, device='cuda', dtype=torch.half))
        torch.cuda.synchronize()

    def dec(r):
        s = time.perf_counter()
        fr = decode(ROOT / r['path'], int(r['width']), int(r['height']), args.nvdec)
        return fr, time.perf_counter() - s

    receipts = {}
    pending = {}
    if args.pipeline and rows:
        def worker(r):
            pending[r['video_id']] = dec(r)
        th = threading.Thread(target=worker, args=(rows[0],)); th.start()
    run_s = time.perf_counter()
    for i, r in enumerate(rows):
        vid = r['video_id']
        n1 = stored[vid]['seconds_1fps']
        s = time.perf_counter()
        if args.pipeline:
            th.join()
            frames, decode_s = pending.pop(vid)
            if i + 1 < len(rows):
                th = threading.Thread(target=worker, args=(rows[i + 1],)); th.start()
        else:
            frames, decode_s = dec(r)
        wait_s = time.perf_counter() - s
        assert len(frames) == stored[vid]['frames_4fps'], (vid, len(frames), stored[vid]['frames_4fps'])
        torch.cuda.reset_peak_memory_stats()
        centre, clip, st = features(model, frames, n1, args.batch, args.gpu_prep)
        dest = out / 'features' / f'{vid}.ivn_large_224_centred4s_1fps.npz'
        np.savez_compressed(dest, centre=centre, clip=clip, timestamps=np.arange(n1, dtype=np.float32))
        receipts[vid] = dict(path=dest.relative_to(ROOT).as_posix(), sha256=sha(dest), video_oid=r['oid'], frames_4fps=len(frames),
                             seconds_1fps=n1, decode_s=round(decode_s, 2), decode_wait_s=round(wait_s, 2),
                             **{f'{k}_s': round(v, 2) for k, v in st.items()},
                             video_total_s=round(time.perf_counter() - s, 2), peak_vram_gib=round(torch.cuda.max_memory_allocated() / 2**30, 2))
        (out / 'receipts.json').write_text(json.dumps(receipts, ensure_ascii=False, indent=1), encoding='utf-8')
        print(json.dumps({vid: receipts[vid]}), flush=True)
    total = time.perf_counter() - run_s
    secs = sum(v['seconds_1fps'] for v in receipts.values())
    (out / 'run_protocol.json').write_text(json.dumps(dict(
        task='S15P31E109-386', code_commit=git_head(), code_sha256=sha(__file__), extract_py_sha256=sha(IVN / 'extract.py'),
        command=' '.join(sys.argv), sdpa=args.sdpa, sdpa_blocks=n_sdpa, sdpa_backend=args.sdpa_backend, gpu_prep=args.gpu_prep, nvdec=args.nvdec, pipeline=args.pipeline,
        batch=args.batch, model=X.MODEL_ID, revision=X.REVISION, weights_sha256=sha(Path(path) / 'model.safetensors'),
        videos=len(receipts), video_seconds=secs, model_load_s=round(load_s, 1), loop_wall_s=round(total, 1),
        seconds_per_video_minute=round(60 * total / secs, 2) if secs else None,
        clock='time.perf_counter wall clock; GPU stages bounded by torch.cuda.synchronize; loop_wall_s excludes model load and warm-up',
        torch=torch.__version__, python=platform.python_version(), device=torch.cuda.get_device_name(),
        ffmpeg=subprocess.run(['ffmpeg', '-version'], capture_output=True, text=True).stdout.splitlines()[0], paid_model_calls=0),
        ensure_ascii=False, indent=1), encoding='utf-8')
    print(f'{len(receipts)} videos, {secs} video-s, loop {total:.1f} s = {60 * total / max(secs, 1):.2f} s per video-minute')


def frames_check(args):
    rows, _ = manifest_rows(args.videos)
    res = {}
    for r in rows:
        w, h = int(r['width']), int(r['height'])
        s = time.perf_counter(); a = decode(ROOT / r['path'], w, h, False); ta = time.perf_counter() - s
        s = time.perf_counter(); b = decode(ROOT / r['path'], w, h, True); tb = time.perf_counter() - s
        same_len = len(a) == len(b)
        d = np.abs(a[:min(len(a), len(b))].astype(np.int16) - b[:min(len(a), len(b))].astype(np.int16))
        res[r['video_id']] = dict(frames_sw=len(a), frames_nvdec=len(b), identical=bool(same_len and not d.any()),
                                  max_abs=int(d.max()), mean_abs=float(d.mean()), sw_s=round(ta, 2), nvdec_s=round(tb, 2))
        print(json.dumps({r['video_id']: res[r['video_id']]}), flush=True)
    out = HERE / 'runs' / args.run
    out.mkdir(parents=True, exist_ok=True)
    (out / 'frames_check.json').write_text(json.dumps(res, indent=1), encoding='utf-8')


def window_change(x, w):
    # Copied from ../20261021_nokey_internvideo_next_features/window_sweep.py (the method behind the stored candidates).
    x = x / np.maximum(np.linalg.norm(x, axis=1, keepdims=True), 1e-12)
    score = np.zeros(len(x))
    for i in range(1, len(x)):
        a, b = x[max(0, i - w):i].mean(0), x[i:i + w].mean(0)
        score[i] = 1 - a @ b / max(np.linalg.norm(a) * np.linalg.norm(b), 1e-10)
    return score


def compare(args):
    import importlib.util  # the IVN folder's run.py puts the repo s1bench on sys.path; loaded by path (this file is also run.py)
    spec = importlib.util.spec_from_file_location('ivn_run', IVN / 'run.py')
    spec.loader.exec_module(importlib.util.module_from_spec(spec))
    from s1bench import methods as M
    out = HERE / 'runs' / args.run
    new = json.loads((out / 'receipts.json').read_text(encoding='utf-8'))
    stored = json.loads((STORED / 'receipts.json').read_text(encoding='utf-8'))
    rows = []
    for vid in new:
        with np.load(ROOT / stored[vid]['path']) as a, np.load(ROOT / new[vid]['path']) as b:
            row = dict(video_id=vid)
            for key in ['centre', 'clip']:
                x, y = a[key].astype(np.float64), b[key].astype(np.float64)
                cos = (x * y).sum(1) / np.maximum(np.linalg.norm(x, axis=1) * np.linalg.norm(y, axis=1), 1e-12)
                row[f'{key}_bit_identical'] = bool(np.array_equal(a[key], b[key]))
                row[f'{key}_cos_min'] = float(cos.min())
                row[f'{key}_max_abs'] = float(np.abs(x - y).max())
                times = np.arange(len(x), dtype=float)
                minutes = len(x) / 60
                for w in (2, 3):
                    rx, ry = M.ranked_peaks(times, window_change(x, w), gap=3), M.ranked_peaks(times, window_change(y, w), gap=3)
                    for per_min in (2, 4, 8):
                        k = max(1, round(per_min * minutes))
                        cx, cy = M.take(times, rx, {str(per_min): k}), M.take(times, ry, {str(per_min): k})
                        row[f'{key}_w{w}_b{per_min}_same'] = cx == cy
                        a_, b_ = set(cx[str(per_min)]), set(cy[str(per_min)])
                        row[f'{key}_w{w}_b{per_min}_changed'] = len(a_ - b_)  # candidates replaced (of k)
        rows.append(row)
    keys = list(rows[0])
    with (out / 'compare.csv').open('w', encoding='utf-8', newline='') as f:
        wr = csv.DictWriter(f, fieldnames=keys); wr.writeheader(); wr.writerows(rows)
    summary = dict(videos=len(rows), bit_identical_all=all(r['centre_bit_identical'] and r['clip_bit_identical'] for r in rows),
                   centre_cos_min=min(r['centre_cos_min'] for r in rows), clip_cos_min=min(r['clip_cos_min'] for r in rows),
                   candidate_sets_same=sum(v for r in rows for k, v in r.items() if k.endswith('_same')),
                   candidate_sets_total=sum(1 for r in rows for k in r if k.endswith('_same')),
                   candidates_replaced=sum(v for r in rows for k, v in r.items() if k.endswith('_changed')),
                   candidates_total=sum(max(1, round(p * len(np.load(ROOT / new[r['video_id']]['path'])['clip']) / 60))
                                        for r in rows for _ in ('centre', 'clip') for _w in (2, 3) for p in (2, 4, 8)),
                   clip_candidates_replaced=sum(v for r in rows for k, v in r.items() if k.startswith('clip_') and k.endswith('_changed')),
                   note='candidates: window change on L2-normalised vectors, ranked_peaks gap 3 s, take k = round(per_min x minutes); same code for stored and new features')
    (out / 'compare_summary.json').write_text(json.dumps(summary, indent=1), encoding='utf-8')
    print(json.dumps(summary, indent=1))


def f1(args):
    """Pooled F1 on Dataset labels for the same candidate rule, stored vs new features (labels read only here)."""
    import importlib.util
    spec = importlib.util.spec_from_file_location('ivn_run', IVN / 'run.py')
    spec.loader.exec_module(importlib.util.module_from_spec(spec))
    from s1bench import methods as M
    from s1bench.dataset import load_boundaries, load_manifest
    from s1bench.evaluate import match
    out = HERE / 'runs' / args.run
    new = json.loads((out / 'receipts.json').read_text(encoding='utf-8'))
    stored = json.loads((STORED / 'receipts.json').read_text(encoding='utf-8'))
    samples = {s.video_id: s for s in load_manifest(ROOT)}
    tot = {}
    for vid in new:
        gt = load_boundaries(samples[vid], 'starts')
        for src, path in (('stored', stored[vid]['path']), ('new', new[vid]['path'])):
            with np.load(ROOT / path) as d:
                for key in ('centre', 'clip'):
                    x = d[key].astype(np.float64)
                    times = np.arange(len(x), dtype=float)
                    for w in (2, 3):
                        ranked = M.ranked_peaks(times, window_change(x, w), gap=3)
                        for per_min in (2, 4, 8):
                            k = max(1, round(per_min * len(x) / 60))
                            cands = M.take(times, ranked, {str(per_min): k})[str(per_min)]
                            for tol in (1.0, 3.0, 5.0):
                                t = tot.setdefault((key, w, per_min, tol, src), [0, 0, 0])
                                t[0] += match(gt, cands, tol)['found']; t[1] += len(gt); t[2] += len(cands)
    rows = []
    for (key, w, per_min, tol, src), (found, labels, cands) in sorted(tot.items()):
        if src != 'stored':
            continue
        fn = tot[(key, w, per_min, tol, 'new')]
        f_old = 2 * found / (labels + cands)
        f_new = 2 * fn[0] / (fn[1] + fn[2])
        rows.append(dict(feature=key, window_s=w, per_min=per_min, tolerance_s=tol, found_stored=found, found_new=fn[0],
                         labels=labels, candidates=cands, f1_stored=round(f_old, 4), f1_new=round(f_new, 4), delta=round(f_new - f_old, 4)))
    with (out / 'f1_dataset.csv').open('w', encoding='utf-8', newline='') as f:
        wr = csv.DictWriter(f, fieldnames=list(rows[0])); wr.writeheader(); wr.writerows(rows)
    print(f'{len(new)} videos; max |F1 delta| = {max(abs(r["delta"]) for r in rows):.4f}; rows with a change: {sum(r["delta"] != 0 for r in rows)}/{len(rows)}')


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest='cmd', required=True)
    e = sub.add_parser('extract'); e.add_argument('--run', required=True); e.add_argument('--videos', nargs='*', default=[])
    e.add_argument('--sdpa', action='store_true'); e.add_argument('--gpu-prep', action='store_true'); e.add_argument('--nvdec', action='store_true')
    e.add_argument('--pipeline', action='store_true'); e.add_argument('--batch', type=int, default=4)
    e.add_argument('--sdpa-backend', choices=['auto', 'efficient', 'cudnn'], default='auto')
    fr = sub.add_parser('frames'); fr.add_argument('--run', required=True); fr.add_argument('--videos', nargs='*', default=[])
    c = sub.add_parser('compare'); c.add_argument('--run', required=True)
    g = sub.add_parser('f1'); g.add_argument('--run', required=True)
    a = p.parse_args()
    {'extract': extract, 'frames': frames_check, 'compare': compare, 'f1': f1}[a.cmd](a)
