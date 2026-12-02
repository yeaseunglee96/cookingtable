"""End-to-end S1 (S5 model) latency for one 10-minute video, per stage, on this machine.

Pipeline measured (same code paths as the features the S5 model was trained on):
  decode_1fps   ffmpeg 1 fps first-frame-per-second select, 224x224 letterbox      (Task128 extract_features.FILTER)
  diff45        3x3 tile RGB/gray differences on the 1 fps frames                     (Task128 spatial_difference)
  embed         MobileNetV3-small features + avg pool, 576-D, batch 64               (torch CPU / torch CUDA / ONNX Runtime CPU)
  decode_4fps   ffmpeg 4 fps, 128x72 area scale, full frame                            (Task193 extract_motion.decode)
  motion        4x4 motion energy + HSV histograms per second                        (Task193 extract_motion.features)
  score         change curves + PCA16 + HGB predict_proba + peak picking             (Task193 bench.frame_features / peaks)
MobileNet weights are not on this PC (the cached features were extracted elsewhere); timing uses the same architecture with
random initialisation, which has identical compute. The HGB is trained once on all primary R0 clips (untimed) and only its
inference is timed. Output: runs/latency/<tag>.json
"""
import torch  # noqa: F401  first: on this Windows PC torch DLLs fail to load after sklearn/cv2
import argparse
import json
import os
import pickle
import platform
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import psutil

HERE = Path(__file__).resolve().parent
# env overrides let the same file run from a flat copy on another host (EC2)
PREV = Path(os.environ.get('S1_PREV', HERE.parent / '20261028_S15P31E109-193_s1_context_f1'))
T128 = Path(os.environ.get('S1_T128', r'C:\Users\rlead\Desktop\git\robotable_hj_workspace\S15P31E109\experiments\boundary_detection\20261022_S15P31E109-128_modular_ai50'))
sys.path.insert(0, str(PREV))
sys.path.insert(0, str(T128))

import bench  # noqa: E402
import extract_motion as em  # noqa: E402
from extract_features import FILTER, spatial_difference  # noqa: E402


def decode_1fps(path, threads):
    cmd = ['ffmpeg', '-hide_banner', '-nostdin', '-threads', str(threads), '-i', str(path), '-an', '-vf', FILTER.replace(',showinfo', ''),
           '-vsync', '0', '-f', 'rawvideo', '-pix_fmt', 'rgb24', 'pipe:1']
    raw = subprocess.run(cmd, capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(-1, 224, 224, 3)


def decode_4fps(path, threads, w, h):
    vf = f'fps={em.FPS},scale={em.W}:{em.H}:flags=area'
    cmd = ['ffmpeg', '-v', 'error', '-threads', str(threads), '-i', str(path), '-vf', vf, '-pix_fmt', 'bgr24', '-f', 'rawvideo', '-']
    raw = subprocess.run(cmd, capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(-1, em.H, em.W, 3)


class Embedder:
    def __init__(self, runtime, threads):
        import torch
        from torch import nn
        from torchvision.models import mobilenet_v3_small
        torch.manual_seed(0)
        torch.set_num_threads(threads)
        self.torch, self.runtime = torch, runtime
        net = nn.Sequential(*(lambda m: (m.features, nn.AdaptiveAvgPool2d(1), nn.Flatten(1)))(mobilenet_v3_small(weights=None))).eval()
        self.mean = np.array([.485, .456, .406], np.float32)[None, :, None, None]
        self.std = np.array([.229, .224, .225], np.float32)[None, :, None, None]
        if runtime == 'onnx':
            import onnxruntime as ort
            p = HERE / 'runs/latency/mobilenet_v3_small_576.onnx'
            p.parent.mkdir(parents=True, exist_ok=True)
            if not p.exists():
                torch.onnx.export(net, torch.zeros(1, 3, 224, 224), str(p), input_names=['x'], output_names=['y'],
                                  dynamic_axes={'x': {0: 'n'}, 'y': {0: 'n'}}, opset_version=17, dynamo=False)
            so = ort.SessionOptions()
            so.intra_op_num_threads = threads
            self.sess = ort.InferenceSession(str(p), so, providers=['CPUExecutionProvider'])
        else:
            self.dev = 'cuda' if runtime == 'cuda' else 'cpu'
            self.net = net.to(self.dev)

    def __call__(self, frames):
        out = []
        for o in range(0, len(frames), 64):
            x = (frames[o:o + 64].transpose(0, 3, 1, 2).astype(np.float32) / 255 - self.mean) / self.std
            if self.runtime == 'onnx':
                out.append(self.sess.run(None, {'x': x})[0])
            else:
                with self.torch.inference_mode():
                    out.append(self.net(self.torch.from_numpy(x).to(self.dev)).cpu().numpy())
        if self.runtime == 'cuda':
            self.torch.cuda.synchronize()
        return np.concatenate(out).astype(np.float32)


def train_s5():
    """Deployed S5: HGB on all primary R0 clips with cached features (same design as bench S5)."""
    clips = bench.load('primary')
    E = np.vstack([c['emb'][c['cand']] for c in clips])
    pca = bench.PCA(16, random_state=bench.SEED).fit(E)
    X = np.vstack([bench.frame_features(c, pca, motion=True)[c['cand']] for c in clips])
    y = np.concatenate([c['y'][c['cand']] for c in clips])
    mdl = bench.make_model('hgb')().fit(X, y)
    params = json.loads((PREV / 'runs/v4_motion.json').read_text('utf8'))['methods']['S5_hgb_pca_motion']['fold_params']
    thr = float(np.median([p['threshold'] for p in params]))
    dist = int(np.median([p['min_distance'] for p in params]))
    return pca, mdl, thr, dist


def run(video, runtime, threads, model):
    proc = psutil.Process()
    st = {}
    t = time.perf_counter(); f1 = decode_1fps(video, threads); st['decode_1fps'] = time.perf_counter() - t
    t = time.perf_counter(); dif, dv = spatial_difference(f1); st['diff45'] = time.perf_counter() - t
    emb_fn = Embedder(runtime, threads)
    emb_fn(f1[:8])  # warm-up (CUDA context / ORT graph); excluded like a resident service
    t = time.perf_counter(); emb = emb_fn(f1); st['embed'] = time.perf_counter() - t
    t = time.perf_counter(); f4 = decode_4fps(video, threads, None, None); st['decode_4fps'] = time.perf_counter() - t
    n = len(f1)
    t = time.perf_counter(); mot, _ = em.features(f4, n); st['motion'] = time.perf_counter() - t
    pca, mdl, thr, dist = model
    t = time.perf_counter()
    c = dict(id='latency', emb=emb, dif=dif, ev=np.ones(n, bool), dv=dv)
    orig = bench.motion_cols
    bench.motion_cols = lambda c_, x=mot: _motion_cols(x, n)
    try:
        X = bench.frame_features(c, pca, motion=True)
    finally:
        bench.motion_cols = orig
    score = mdl.predict(X)
    cand = np.ones(n, bool); cand[0] = False
    preds = bench.peaks(score, cand, thr, dist)
    st['score'] = time.perf_counter() - t
    total = sum(st.values())
    return dict(stages_s=st, total_s=total, seconds_of_video=n, rtf=total / n, minutes_per_10min=total / n * 600 / 60,
                boundaries=len(preds), peak_working_set_mb=getattr(proc.memory_info(), 'peak_wset', 0) / 2 ** 20)


def _motion_cols(x, n):
    """Same transform as bench.motion_cols, from in-memory features instead of the cached npz."""
    rn = bench.robust_norm
    g, chi = x[:, 33], x[:, 35]
    shifted = [np.array([v[i + o] if 0 <= i + o < n else 0.0 for i in range(n)]) for v in (g, chi) for o in (-2, -1, 1, 2)]
    return np.column_stack([x[:, :36], rn(g), rn(chi), np.r_[0, np.diff(g)]] + shifted)


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--video', required=True)
    ap.add_argument('--configs', default='cpu:4,cpu:1,onnx:4,onnx:1,cuda:4')
    ap.add_argument('--tag', required=True)
    ap.add_argument('--save-model', help='pickle the trained S5 (pca, hgb, thr, dist) for another host')
    ap.add_argument('--load-model', help='use a pickled S5 instead of training (host without the feature cache)')
    a = ap.parse_args()
    t = time.perf_counter()
    model = pickle.loads(Path(a.load_model).read_bytes()) if a.load_model else train_s5()
    train_s = time.perf_counter() - t
    if a.save_model:
        Path(a.save_model).write_bytes(pickle.dumps(model))
    out = dict(tag=a.tag, video=Path(a.video).name, model_source=a.load_model and Path(a.load_model).name, host=platform.node(), cpu=platform.processor(), logical_cpus=psutil.cpu_count(),
               ram_gb=psutil.virtual_memory().total / 2 ** 30, gpu=torch.cuda.get_device_name(0) if torch.cuda.is_available() else None,
               weights='random init (same architecture/compute as frozen ImageNet weights)', hgb_train_s_untimed=train_s, results={})
    for cfg in a.configs.split(','):
        rt, th = cfg.split(':')
        if rt == 'cuda' and not torch.cuda.is_available():
            continue
        r = run(a.video, rt, int(th), model)
        out['results'][cfg] = r
        print(cfg, {k: round(v, 1) for k, v in r['stages_s'].items()}, f"total {r['total_s']:.1f}s -> {r['minutes_per_10min']:.2f} min / 10 min", flush=True)
    (HERE / 'runs/latency').mkdir(parents=True, exist_ok=True)
    (HERE / 'runs/latency' / f'{a.tag}.json').write_text(json.dumps(out, indent=1), encoding='utf-8')
