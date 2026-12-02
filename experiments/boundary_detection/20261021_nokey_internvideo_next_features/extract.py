"""InternVideo-Next Large per-second features for Dataset videos (local weights, no API calls).

    python extract.py --run 20261021_ivn_large_v1 [--videos sha256-03c4 ...]

Model: revliter/internvideo_next_large_p14_res224_f16 (linked from the official OpenGVLab
InternVideo-Next collection), pinned revision. Its code imports flash_attn/easydict at module
level; neither is installed here, so placeholder modules are registered before loading and the
model is built with use_flash_attn = use_fused_rmsnorm = use_fused_mlp = False. That non-fused
path is the code's own reference implementation (same RMSNorm weights, same pre-norm residual
stream); the fused MLP uses tanh-approximated GELU, so every block's activation is set to
GELU(approximate='tanh') to match. Missing/unexpected weight keys are asserted to be empty.

Sampling: the s1bench 4 fps stream (ffmpeg fps=4; the 1 fps frame t is 4 fps frame 4t, the
same frame EmbeddingGemma saw), shortest edge resized to 224 then centre-cropped to 224x224,
ImageNet normalisation (preprocessor_config.json). One 16-frame (4 s) window per second, centred
on that second (a shared sliding window caused a 2 s periodic artefact in the first smoke test,
cross-window cosine 0.936 vs 0.972 within). Output per video: centre (n, 1024) = token mean of
the second's own frame; clip (n, 1024) = token mean of the whole 4 s window; timestamps.
"""
import argparse
import hashlib
import json
import platform
import subprocess
import sys
import time
import types
from pathlib import Path

import numpy as np
import torch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
MODEL_ID = 'revliter/internvideo_next_large_p14_res224_f16'
REVISION = 'b14495944fe821fbc2fbdd7f01404508ba0d5a6f'
CACHE = Path(r'C:\Users\SSAFY\data\hf_cache')
GEMMA = ROOT / 'experiments/boundary_detection/20261020_s1bench_unified/runs/20261019_unified/features'
EXCLUDED_ANNOTATORS = {'장효준', '박재현'}
EXCLUDED_VIDEOS = {'sha256-e65db103d9c6'}
SIZE, WIN, STRIDE = 224, 16, 8
MEAN = np.array([0.485, 0.456, 0.406], np.float32)
STD = np.array([0.229, 0.224, 0.225], np.float32)


def sha(p):
    h = hashlib.sha256()
    with Path(p).open('rb') as f:
        for b in iter(lambda: f.read(8 << 20), b''):
            h.update(b)
    return h.hexdigest()


def load_model():
    # Import transformers first so its own flash-attention probe sees the real environment.
    from huggingface_hub import snapshot_download
    from transformers import AutoConfig, AutoModel
    import transformers.modeling_utils  # noqa: F401
    for name in ['flash_attn', 'flash_attn.flash_attn_interface', 'flash_attn.bert_padding', 'flash_attn.modules',
                 'flash_attn.modules.mlp', 'flash_attn.ops', 'flash_attn.ops.rms_norm', 'easydict']:
        mod = types.ModuleType(name)
        for attr in ['flash_attn_varlen_qkvpacked_func', 'unpad_input', 'pad_input', 'FusedMLP', 'DropoutAddRMSNorm', 'EasyDict']:
            setattr(mod, attr, None)  # never called: all fused paths are disabled below
        sys.modules.setdefault(name, mod)
    path = snapshot_download(MODEL_ID, revision=REVISION, cache_dir=str(CACHE))
    config = AutoConfig.from_pretrained(path, trust_remote_code=True)
    config.model_config.update(use_flash_attn=False, use_fused_rmsnorm=False, use_fused_mlp=False)
    model, info = AutoModel.from_pretrained(path, config=config, trust_remote_code=True, output_loading_info=True)
    assert not info['missing_keys'] and not info['unexpected_keys'], info
    for blk in model.model.blocks:
        blk.mlp.act = torch.nn.GELU(approximate='tanh')
    return model.cuda().half().eval(), path


def decode(video, width, height):
    """4 fps RGB frames, shortest edge 224, centre crop 224."""
    scale = f'scale=-2:{SIZE}' if width >= height else f'scale={SIZE}:-2'
    w, h = (round(width * SIZE / height / 2) * 2, SIZE) if width >= height else (SIZE, round(height * SIZE / width / 2) * 2)
    cmd = ['ffmpeg', '-hide_banner', '-loglevel', 'error', '-i', str(video), '-an', '-sn',
           '-vf', f'fps=4,{scale}:flags=bilinear', '-f', 'rawvideo', '-pix_fmt', 'rgb24', 'pipe:1']
    raw = subprocess.run(cmd, capture_output=True, check=True).stdout
    frames = np.frombuffer(raw, np.uint8).reshape(-1, h, w, 3)
    top, left = (h - SIZE) // 2, (w - SIZE) // 2
    return frames[:, top:top + SIZE, left:left + SIZE]


@torch.inference_mode()
def features(model, frames, n1, batch=4):
    """One 16-frame window per second, centred on that second's frame (4 fps index 4t at window
    position 8; edges clamp-padded). Every second is encoded at the same window position, so no
    window-switch artefact. Returns centre-frame token mean and whole-clip token mean, both (n1, 1024)."""
    n = len(frames)
    centre = np.zeros((n1, 1024), np.float32)
    clip = np.zeros((n1, 1024), np.float32)
    for b in range(0, n1, batch):
        ts = list(range(b, min(b + batch, n1)))
        idx = np.clip(np.array([[4 * t - 8 + j for j in range(WIN)] for t in ts]), 0, n - 1)
        x = ((frames[idx].astype(np.float32) / 255. - MEAN) / STD).transpose(0, 4, 1, 2, 3)  # B,C,T,H,W
        tokens = model.extract_features(torch.from_numpy(np.ascontiguousarray(x)).cuda().half())
        tok = tokens.float().reshape(len(ts), WIN, -1, 1024)
        centre[b:b + len(ts)] = tok[:, 8].mean(1).cpu().numpy()
        clip[b:b + len(ts)] = tok.mean((1, 2)).cpu().numpy()
    return centre, clip


def main(args):
    import csv
    out = HERE / 'runs' / args.run
    (out / 'features').mkdir(parents=True, exist_ok=True)
    model, path = load_model()
    with (ROOT / 'Dataset/manifest.csv').open(encoding='utf-8', newline='') as f:
        rows = [r for r in csv.DictReader(f) if args.include_excluded or (r['annotator'] not in EXCLUDED_ANNOTATORS and r['video_id'] not in EXCLUDED_VIDEOS)]
    if args.videos:
        rows = [r for r in rows if any(r['video_id'].startswith(v) for v in args.videos)]
    receipts = {}
    rp = out / 'receipts.json'
    if rp.exists():
        receipts = json.loads(rp.read_text(encoding='utf-8'))
    for r in rows:
        vid = r['video_id']
        dest = out / 'features' / f'{vid}.ivn_large_224_centred4s_1fps.npz'
        if dest.exists():
            continue
        t0 = time.perf_counter()
        with np.load(GEMMA / f'{vid}.egemma2_280tok_full_1fps_fp32.npz') as g:
            n1 = len(g['frames'])  # same 1 fps grid and length as the Gemma rows
        frames = decode(ROOT / r['path'], int(r['width']), int(r['height']))
        assert len(frames) >= 4 * (n1 - 1) + 1, (vid, len(frames), n1)
        centre, clip = features(model, frames, n1)
        np.savez_compressed(dest, centre=centre, clip=clip, timestamps=np.arange(n1, dtype=np.float32))
        receipts[vid] = dict(path=dest.relative_to(ROOT).as_posix(), sha256=sha(dest), video_oid=r['oid'], frames_4fps=len(frames),
                             seconds_1fps=n1, extract_seconds=round(time.perf_counter() - t0, 1))
        rp.write_text(json.dumps(receipts, ensure_ascii=False, indent=1), encoding='utf-8')
        print(json.dumps({vid: receipts[vid]}), flush=True)
    (out / 'extract_protocol.json').write_text(json.dumps(dict(
        model=MODEL_ID, revision=REVISION, weights_sha256=sha(Path(path) / 'model.safetensors'),
        modeling_sha256=sha(Path(path) / 'modeling_internvideo_next.py'), code_sha256=sha(__file__),
        fused_paths_disabled=True, gelu='tanh (matches fused MLP)', input='4 fps, shortest edge 224, centre crop 224, ImageNet norm',
        window_frames=WIN, window='one 16-frame (4 s) window per second, second t = window position 8, edges clamp-padded', pooling='centre: mean of 256 patch tokens of the centre frame; clip: mean over all 16x256 tokens',
        excluded_annotators=[] if args.include_excluded else sorted(EXCLUDED_ANNOTATORS), excluded_videos=[] if args.include_excluded else sorted(EXCLUDED_VIDEOS),
        torch=torch.__version__, python=platform.python_version(), device=torch.cuda.get_device_name(), paid_model_calls=0),
        ensure_ascii=False, indent=1), encoding='utf-8')


if __name__ == '__main__':
    p = argparse.ArgumentParser(); p.add_argument('--run', required=True); p.add_argument('--videos', nargs='*', default=[])
    p.add_argument('--include-excluded', action='store_true', help='do not apply the default annotator/video exclusion (use with --videos)')
    main(p.parse_args())
