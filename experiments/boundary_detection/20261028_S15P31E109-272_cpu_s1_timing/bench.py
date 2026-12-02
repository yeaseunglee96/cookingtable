"""CPU-only S1 stage timing limited to 4 threads / 4 logical CPUs (approximation of a 4-vCPU server).

Run through launch(): the child process gets OMP/MKL thread limits and CPU affinity before
torch is imported, and CUDA is hidden. Measures wall time (time.perf_counter, monotonic),
process CPU time (user+system; FFmpeg child sampled separately) and peak RSS per stage.
No model downloads, no external or paid calls.
"""
import argparse
import ast
import hashlib
import importlib.util
import json
import os
import platform
import re
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent


def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


class Peak:
    """Poll RSS of this process and its live children every 20 ms."""

    def __init__(self, psutil):
        self.ps, self.proc, self.peak, self.stop = psutil, psutil.Process(), 0, threading.Event()

    def _rss(self):
        total = self.proc.memory_info().rss
        for c in self.proc.children(recursive=True):
            try:
                total += c.memory_info().rss
            except self.ps.Error:
                pass
        return total

    def __enter__(self):
        self.peak = self._rss()
        self.t = threading.Thread(target=self._run, daemon=True)
        self.t.start()
        return self

    def _run(self):
        while not self.stop.wait(.02):
            try:
                self.peak = max(self.peak, self._rss())
            except self.ps.Error:
                pass

    def __exit__(self, *a):
        self.stop.set()
        self.t.join()
        self.peak = max(self.peak, self._rss())


def stage(psutil, name, fn, records, child_cpu=None):
    proc = psutil.Process()
    c0 = proc.cpu_times()
    with Peak(psutil) as pk:
        w0 = time.perf_counter()
        out = fn()
        wall = time.perf_counter() - w0
    c1 = proc.cpu_times()
    cpu = (c1.user - c0.user) + (c1.system - c0.system)
    if child_cpu is not None:
        cpu += child_cpu[0]
    records[name] = {'wall_s': wall, 'cpu_s': cpu, 'peak_rss_bytes': pk.peak}
    return out


def decode(psutil, ffmpeg, filt, media, threads, child_cpu, hwaccel='none'):
    # Same command as the 576-d extractor except -threads (2 there, config value here).
    # hwaccel=cuda decodes on NVDEC; frames come back to system memory so the CPU filter chain is unchanged.
    hw = [] if hwaccel == 'none' else ['-hwaccel', hwaccel]
    cmd = [ffmpeg, '-hide_banner', '-nostdin', '-threads', str(threads), *hw, '-i', str(media), '-an', '-vf', filt,
           '-vsync', '0', '-f', 'rawvideo', '-pix_fmt', 'rgb24', 'pipe:1']
    p = psutil.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    last = [0.]
    chunks, err = [], []

    def drain(stream, sink):
        for block in iter(lambda: stream.read(1 << 20), b''):
            sink.append(block)
    t1 = threading.Thread(target=drain, args=(p.stdout, chunks))
    t2 = threading.Thread(target=drain, args=(p.stderr, err))
    t1.start(); t2.start()
    while p.poll() is None:
        try:
            ct = p.cpu_times()
            last[0] = ct.user + ct.system
        except psutil.Error:
            pass
        time.sleep(.05)
    t1.join(); t2.join()
    # CPU time after the last sample is lost; the 50 ms sampling gap is an undercount bound.
    child_cpu[0] = last[0]
    if p.returncode:
        raise RuntimeError(b''.join(err).decode('utf-8', 'replace')[-2000:])
    import numpy as np
    raw = b''.join(chunks)
    frames = np.frombuffer(raw, np.uint8).reshape(-1, 224, 224, 3)
    log = b''.join(err).decode('utf-8', 'replace')
    times = np.array([float(t) for t in re.findall(r'\bn:\s*\d+\s+pts:\s*-?\d+\s+pts_time:([\d.eE+\-]+)', log)])
    assert len(times) == len(frames) > 0
    return frames, times


def worker(args):
    import numpy as np
    # OpenCV must load before torchvision: the reverse order fails with a DLL load error in this env.
    import cv2
    import psutil
    import torch
    from torch import nn
    from torchvision.models import mobilenet_v3_small
    import yaml
    import joblib

    cfg = yaml.safe_load((HERE / 'config.yaml').read_text(encoding='utf-8'))
    repo = Path(args.repo)
    torch.set_num_threads(cfg['threads'])
    torch.set_num_interop_threads(1)
    dev = torch.device(args.device)
    if args.device == 'cpu':
        assert not torch.cuda.is_available(), 'CUDA must be hidden for a CPU-only measurement'
    repeats = args.repeats or cfg['repeats']

    # Extractor helpers (filter string and spatial_difference) taken unchanged from the 576-d extractor.
    ex_src = (repo / cfg['extractor']).read_text(encoding='utf-8-sig')
    tree = ast.parse(ex_src)
    ns = {'np': np, 'cv2': cv2}
    nodes = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'spatial_difference']
    exec(compile(ast.Module(body=nodes, type_ignores=[]), 'extractor', 'exec'), ns)
    filt = json.loads((repo / Path(cfg['extractor']).parent / 'features/extractor.json').read_text(encoding='utf-8'))['ffmpeg_filter']

    # Frozen S1 models from the human-development evaluation (S15P31E109-193 frozen_v3).
    M = repo / 'experiments/boundary_detection/20261026_S15P31E109-193_mobile_context'
    spec = importlib.util.spec_from_file_location('mobile_ctx', M / 'run.py')
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    p, c = m.p, m.c
    best = next(x for x in p.read(M / 'runs/mobile_v1/results.json')['rows'] if x['id'] == p.read(M / 'runs/mobile_v1/selection_freeze.json')['best'])
    old = p.read(p.H / 'runs/night_v1/results.json')['rows'][0]
    # KTS and the repetition rule exactly as in S15P31E109-271.
    kspec = importlib.util.spec_from_file_location('k271', args.kts_code)
    k271 = importlib.util.module_from_spec(kspec)
    kspec.loader.exec_module(k271)

    startup = {}

    def load_models():
        enc = mobilenet_v3_small(weights=None)
        enc.load_state_dict(torch.load(cfg['weights'], map_location='cpu', weights_only=True))
        enc = nn.Sequential(enc.features, nn.AdaptiveAvgPool2d(1), nn.Flatten(1)).to(dev, memory_format=torch.channels_last).eval().requires_grad_(False)
        ck = torch.load(p.H / 'runs/night_v1/trials/trial001/checkpoint.pt', map_location='cpu', weights_only=False)
        base = p.Head(len(ck['mean']), old['spec']); base.load_state_dict(ck['state_dict']); base.to(dev).eval()
        vck = torch.load(M / 'runs/mobile_v1' / best['model_dir'] / 'step0800.pt', map_location='cpu', weights_only=False)
        ver = c.Verifier(len(vck['mean']), 32); ver.load_state_dict(vck['state_dict']); ver.to(dev).eval()
        hgb = joblib.load(repo / cfg['hgb_model'])
        with torch.inference_mode():  # warm-up, excluded from per-video stages
            enc(torch.zeros(cfg['encoder_batch'], 3, 224, 224, device=dev).contiguous(memory_format=torch.channels_last)).cpu()
        return enc, ck, base, vck, ver, hgb
    enc, ck, base, vck, ver, hgb = stage(psutil, 'model_load_and_warmup', load_models, startup)

    def onnx_session():
        if args.skip_onnx:
            return None, None, None
        import onnxruntime as ort
        path = Path(args.out).with_suffix('.mobilenet576.onnx')
        if not path.exists():
            # Export a deep copy: torch.onnx.export leaves shared submodules in training mode,
            # which silently switched the PyTorch encoder's BatchNorm to batch statistics (run v1).
            import copy
            plain = copy.deepcopy(enc).to(memory_format=torch.contiguous_format).eval()
            torch.onnx.export(plain, torch.zeros(1, 3, 224, 224), str(path), input_names=['x'], output_names=['y'],
                              dynamic_axes={'x': {0: 'n'}, 'y': {0: 'n'}}, opset_version=17, dynamo=False)
        so = ort.SessionOptions()
        so.intra_op_num_threads = cfg['threads']; so.inter_op_num_threads = 1
        so.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
        sess = ort.InferenceSession(str(path), so, providers=['CPUExecutionProvider'])
        sess.run(None, {'x': np.zeros((cfg['encoder_batch'], 3, 224, 224), np.float32)})  # warm-up
        return sess, ort.__version__, sha(path)
    sess, ort_version, onnx_sha = stage(psutil, 'onnx_export_and_warmup', onnx_session, startup)
    assert not any(mod.training for mod in enc.modules()), 'encoder must stay in eval mode'
    m.CURRENT_WINDOW = best['window']; c.descriptors = m.compact_descriptor
    ctx_cfg = p.read(m.CONTEXT / 'config.yaml')
    mean = torch.tensor([.485, .456, .406], device=dev)[None, :, None, None]
    std = torch.tensor([.229, .224, .225], device=dev)[None, :, None, None]
    audit = json.loads((Path(args.kts_code).parent / 'inputs/label-audit-10-data.json').read_text(encoding='utf-8'))
    segs = [s for clip in audit['clips'] for s in clip['segments']]

    if args.barrier:
        # Concurrency runs: report ready after model load, then wait so all workers start decoding together.
        bar = Path(args.barrier)
        (bar / f'ready-{os.getpid()}').write_text(str(os.getpid()), encoding='utf-8')
        while not (bar / 'go').exists():
            time.sleep(.01)
    results = []
    for media in args.media:
        media = Path(media)
        for rep in range(repeats):
            st, child = {}, [0.]
            t_start = time.time()
            frames, times = stage(psutil, 'a_decode_1fps', lambda: decode(psutil, cfg['ffmpeg'], filt, media, cfg['threads'], child, args.hwaccel), st, child)

            def embed():
                out = []
                with torch.inference_mode():
                    for k in range(0, len(frames), cfg['encoder_batch']):
                        x = torch.from_numpy(frames[k:k + cfg['encoder_batch']].copy()).to(dev).permute(0, 3, 1, 2).float() / 255.
                        out.append(enc(((x - mean) / std).contiguous(memory_format=torch.channels_last)).cpu().numpy())
                return np.concatenate(out)
            emb = stage(psutil, 'b_mobilenet576_torch_cpu', embed, st)

            def embed_ort():
                out = []
                for k in range(0, len(frames), cfg['encoder_batch']):
                    x = frames[k:k + cfg['encoder_batch']].astype(np.float32).transpose(0, 3, 1, 2) / 255.
                    x = (x - np.array([.485, .456, .406], np.float32)[None, :, None, None]) / np.array([.229, .224, .225], np.float32)[None, :, None, None]
                    out.append(sess.run(None, {'x': np.ascontiguousarray(x, np.float32)})[0])
                return np.concatenate(out)
            if not args.skip_onnx:
                emb_ort = stage(psutil, 'b2_mobilenet576_onnxruntime_cpu', embed_ort, st)
                st['b2_mobilenet576_onnxruntime_cpu']['max_abs_diff_vs_torch'] = float(np.abs(emb_ort - emb).max())
                assert st['b2_mobilenet576_onnxruntime_cpu']['max_abs_diff_vs_torch'] < 1e-3, 'ORT and torch embeddings disagree'
                del emb_ort

            def kts():
                n = max(round(cfg['kts_rate_per_minute'] * times[-1] / 60), 1)
                cuts, _ = k271.kts_all_counts(emb, n, 1)
                return [float(times[i]) for i in cuts[min(n, max(cuts))]]
            stage(psutil, 'c_kts_6_per_min', kts, st)

            def tcn():
                diff, valid = ns['spatial_difference'](frames)
                d = np.column_stack([diff, valid]).astype(np.float32)
                dx = np.column_stack([d, np.r_[np.zeros_like(d[:1]), np.abs(np.diff(d, axis=0))]])
                with torch.inference_mode():
                    xx = torch.from_numpy(np.clip((dx - ck['mean']) / ck['std'], -10, 10).T.copy())[None].to(dev)
                    bscore = torch.sigmoid(base(xx))[0].cpu().numpy()
                e = emb / np.maximum(np.linalg.norm(emb, axis=1, keepdims=True), 1e-8)
                item = {'id': 'v', 'times': times, 'duration': float(times[-1]), 'mask': valid,
                        'features': {'difference': dx, 'embedding': np.column_stack([e, np.r_[np.zeros_like(e[:1]), np.abs(np.diff(e, axis=0))]])}}
                # CPU port of context_confirm.verifier_predict (the original calls CUDA).
                idx = c.proposal_indices(item, bscore, ctx_cfg)
                x = c.descriptors(item, bscore, 'embedding')[idx]
                if len(idx):
                    with torch.inference_mode():
                        ver(torch.from_numpy(np.clip((x - vck['mean']) / vck['std'], -10, 10)).float().to(dev)).cpu()
                return len(idx)
            stage(psutil, 'd1_difference_tcn_verifier', tcn, st)
            rng = np.random.default_rng(0)
            # HGB input is synthetic: same row count and 18 features as the saved model; tree cost barely depends on values.
            stage(psutil, 'd2_hgb_predict_synthetic_input', lambda: hgb.predict(rng.standard_normal((len(times), hgb.n_features_in_)).astype(np.float32)), st)
            stage(psutil, 'e_repetition_rule', lambda: k271.merge_repetition(segs, cfg['repetition_rule']['max_segment_s'], cfg['repetition_rule']['min_alternation_segments']), st)
            results.append({'media': media.name, 'repeat': rep, 'samples': int(len(times)), 'duration_s': float(times[-1]) + 1, 'stages': st,
                            't_start_epoch': t_start, 't_end_epoch': time.time()})
            print(media.name, rep, {k: round(v['wall_s'], 3) for k, v in st.items()}, flush=True)
            del frames, emb
    out = {'schema_version': 'robotable.cpu-s1-timing.v1', 'created_at': datetime.now(timezone.utc).isoformat(),
           'approximation': 'This PC limited to 4 threads/4 logical CPUs; NOT a measurement on the AWS server',
           'clock': {'wall': 'time.perf_counter (monotonic) around each stage', 'cpu': 'process user+system delta; FFmpeg child CPU sampled every 50 ms (undercount up to one interval)',
                     'memory': 'peak RSS of this process plus live children, polled every 20 ms'},
           'environment': {'cpu': args.cpu_name, 'platform': platform.platform(), 'python': sys.version.split()[0], 'torch': torch.__version__,
                           'torch_threads': torch.get_num_threads(), 'affinity': psutil.Process().cpu_affinity(),
                           'device': args.device, 'cuda_device': torch.cuda.get_device_name(0) if args.device == 'cuda' else None, 'decode_hwaccel': args.hwaccel,
                           'env': {k: os.environ.get(k) for k in ('OMP_NUM_THREADS', 'MKL_NUM_THREADS', 'CUDA_VISIBLE_DEVICES')}},
           'inputs': {Path(x).name: sha(x) for x in args.media}, 'startup': startup,
           'code_sha256': sha(__file__), 'config_sha256': sha(HERE / 'config.yaml'), 'kts_code_sha256': sha(args.kts_code),
           'model_sha256': {'mobilenet': sha(cfg['weights']), 'hgb': sha(repo / cfg['hgb_model']), 'onnx_export': onnx_sha},
           'onnxruntime': {'version': ort_version, 'python': sys.executable, 'skipped': bool(args.skip_onnx)},
           'new_model_calls': 0, 'results': results}
    Path(args.out).write_text(json.dumps(out, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')


def launch(args):
    # CUDA_VISIBLE_DEVICES='' is dropped on Windows, so -1 hides the GPU. The ONNX venv reuses the
    # conda env's packages; its Library/bin must be on PATH for OpenCV's DLLs.
    conda_bin = str(Path(sys.base_prefix) / 'Library' / 'bin')
    env = dict(os.environ, OMP_NUM_THREADS='4', MKL_NUM_THREADS='4', OPENBLAS_NUM_THREADS='4',
               PYTHONIOENCODING='utf-8', PATH=conda_bin + os.pathsep + os.environ.get('PATH', ''))
    if args.device == 'cpu':
        env['CUDA_VISIBLE_DEVICES'] = '-1'
    import psutil
    cpu_name = subprocess.run(['powershell', '-NoProfile', '-Command', '(Get-CimInstance Win32_Processor).Name'],
                              capture_output=True, text=True).stdout.strip()
    cmd = [sys.executable, '-I', __file__, '--worker', '--cpus', args.cpus, '--repo', args.repo, '--kts-code', args.kts_code, '--out', args.out,
           '--cpu-name', cpu_name, '--device', args.device, '--hwaccel', args.hwaccel, '--repeats', str(args.repeats),
           *(['--skip-onnx'] if args.skip_onnx else []), *(['--barrier', args.barrier] if args.barrier else []), '--media', *args.media]
    child = subprocess.Popen(cmd, env=env)
    # i7-13700H: logical 0-11 are P-cores (2 threads each), 12-19 E-cores (1 thread each), read from
    # GetSystemCpuSetInformation EfficiencyClass. 0-3 = 2 P-cores x 2 threads, shaped like t3.xlarge.
    psutil.Process(child.pid).cpu_affinity([int(x) for x in args.cpus.split(',')])
    return child.wait()


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--worker', action='store_true')
    ap.add_argument('--cpus', default='0,1,2,3')
    ap.add_argument('--repo', required=True)
    ap.add_argument('--kts-code', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--cpu-name', default='unknown')
    ap.add_argument('--media', nargs='+', required=True)
    ap.add_argument('--device', choices=['cpu', 'cuda'], default='cpu')
    ap.add_argument('--hwaccel', choices=['none', 'cuda'], default='none')
    ap.add_argument('--repeats', type=int, default=0, help='0 = config value')
    ap.add_argument('--skip-onnx', action='store_true')
    ap.add_argument('--barrier', help='directory: write ready-<pid>, wait for go (concurrency runs)')
    a = ap.parse_args()
    if a.out and Path(a.out).exists() and not a.worker:
        raise SystemExit(f'{a.out} exists; choose a new run path')
    sys.exit(worker(a) if a.worker else launch(a))
