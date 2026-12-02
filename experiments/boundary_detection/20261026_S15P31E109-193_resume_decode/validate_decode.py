"""Decode-only continuation: paired ABBA trials, no learned model or label reads."""
import argparse
import ast
import hashlib
import json
import math
from pathlib import Path
import re
import statistics
import subprocess
import time
from datetime import datetime


def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for chunk in iter(lambda: f.read(4 * 1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def write(path, value):
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--source-repo', required=True, type=Path)
    ap.add_argument('--out', required=True, type=Path)
    args = ap.parse_args()
    repo = args.source_repo.resolve()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    # Exclusive creation prevents two workers from sharing this run directory.
    write(out / 'owner.json', {'pid': __import__('os').getpid(), 'created_at': datetime.now().astimezone().isoformat()})
    import imageio_ffmpeg
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    human = repo / 'experiments/boundary_detection/20261026_S15P31E109-193_human_dev'
    source_protocol = human / 'runs/frozen_v3/protocol.json'
    prior = human / 'runs/decode_hw_v1/protocol.json'
    rows = json.loads(source_protocol.read_text(encoding='utf-8'))['manifest_rows']
    seen = {r['video_id'] for r in json.loads(prior.read_text(encoding='utf-8'))['profiles']}
    selected = sorted((r for r in rows if r['video_id'] not in seen), key=lambda r: float(r['duration_s']))[:3]
    assert len(selected) == 3
    extractor = repo / 'experiments/boundary_detection/20261022_S15P31E109-128_modular_ai50/extract_features.py'
    tree = ast.parse(extractor.read_text(encoding='utf-8'))
    filt = next(ast.literal_eval(n.value) for n in tree.body if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'FILTER' for t in n.targets))
    assert ',scale=' in filt
    old_stop = human / 'research_stop.json'
    historical = {str(p): sha(p) for p in [source_protocol, prior, extractor, old_stop]}
    filters = {'software': filt, 'cuda_select_then_download': filt.replace(',scale=', ',hwdownload,format=nv12,scale=', 1)}
    protocol = {
        'jira': 'S15P31E109-193', 'run_id': out.name,
        'at': datetime.now().astimezone().isoformat(),
        'question': 'Does sample-before-host-transfer preserve exact RGB/PTS on three additional development files with repeated paired timing?',
        'selection_rule': 'Three shortest duration human-development16 files excluding prior two-file decode pilot; chosen without reading labels or outputs.',
        'profiles': [{k: r[k] for k in ['video_id', 'oid', 'path', 'duration_s']} for r in selected],
        'order': ['software', 'cuda_select_then_download', 'cuda_select_then_download', 'software'],
        'acceptance': 'All frame counts, sampled RGB SHA256 and parsed PTS arrays identical to paired software reference; explicit CUDA surfaces, no fallback.',
        'scope': 'decode/filter/pipe capture and process startup only; hash/checks/log writes outside timer; no encoder/model/labels/API/RunPod; OS/driver cache not flushed; ABBA order reduces but does not eliminate order/thermal bias.',
        'filters': filters, 'historical_source_sha256': historical,
        'code_sha256': sha(__file__), 'ffmpeg_sha256': sha(ffmpeg),
        'model_inference': False, 'model_based_test': False,
        'paid_calls': 0, 'sealed_test_access': False,
        'timeout_per_decode_s': 180,
        'gpu': subprocess.check_output(['nvidia-smi', '--query-gpu=name,driver_version,memory.total', '--format=csv,noheader'], text=True, creationflags=subprocess.CREATE_NO_WINDOW).strip(),
    }
    write(out / 'protocol.json', protocol)
    records = []
    errors = []
    for row in selected:
        media = repo / row['path']
        assert sha(media) == row['oid'].removeprefix('sha256:'), 'Input media hash changed'
        reference = None
        for index, policy in enumerate(protocol['order']):
            if (out.parent.parent / 'STOP').exists():
                raise InterruptedError('New continuation stop requested')
            options = [] if policy == 'software' else ['-hwaccel', 'cuda', '-hwaccel_output_format', 'cuda']
            cmd = [ffmpeg, '-hide_banner', '-nostdin', '-threads', '2', *options, '-i', str(media), '-an', '-vf', filters[policy], '-vsync', '0', '-f', 'rawvideo', '-pix_fmt', 'rgb24', 'pipe:1']
            start = time.perf_counter()
            result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=180, creationflags=subprocess.CREATE_NO_WINDOW)
            wall = time.perf_counter() - start
            log = result.stderr.decode('utf-8', errors='replace')
            name = f"{row['video_id']}_{index:02d}_{policy}"
            (out / (name + '.stderr.log')).write_text(log, encoding='utf-8')
            pts = [float(t) for t in re.findall(r'\bn:\s*\d+\s+pts:\s*-?\d+\s+pts_time:([\d.eE+\-]+)', log)]
            frames, remainder = divmod(len(result.stdout), 224 * 224 * 3)
            valid = result.returncode == 0 and not remainder and len(pts) == frames > 0 and all(math.isfinite(t) for t in pts) and all(a < b for a, b in zip(pts, pts[1:])) and len({math.floor(t + 1e-6) for t in pts}) == len(pts)
            current = {'rgb_sha256': hashlib.sha256(result.stdout).hexdigest(), 'frames': frames, 'pts': pts}
            if reference is None and valid:
                reference = current
            exact = valid and current == reference
            rec = {'video_id': row['video_id'], 'repeat_index': index, 'policy': policy, 'wall_s': wall, 'duration_s': float(row['duration_s']), 'rtf': wall / float(row['duration_s']), 'returncode': result.returncode, 'valid': valid, 'rgb_pts_exact': exact, **current, 'command': cmd}
            records.append(rec)
            write(out / 'records.json', records)
            print(json.dumps({k: rec[k] for k in ['video_id', 'repeat_index', 'policy', 'wall_s', 'valid', 'rgb_pts_exact']}), flush=True)
            if not exact:
                errors.append(name)
    summaries = []
    for row in selected:
        rr = [r for r in records if r['video_id'] == row['video_id']]
        sw = statistics.median(r['wall_s'] for r in rr if r['policy'] == 'software')
        hw = statistics.median(r['wall_s'] for r in rr if r['policy'] != 'software')
        summaries.append({'video_id': row['video_id'], 'software_median_s': sw, 'cuda_median_s': hw, 'speedup': sw / hw})
    assert all(sha(p) == digest for p, digest in historical.items()), 'Historical source changed during run'
    completion = {'at': datetime.now().astimezone().isoformat(), 'status': 'COMPLETE' if not errors else 'REJECTED', 'decode_calls': len(records), 'exact_records': sum(r['rgb_pts_exact'] for r in records), 'summaries': summaries, 'errors': errors, 'historical_hashes_unchanged': True, 'model_calls': 0, 'promotion_allowed': False, 'limitations': 'Decode-only; no claim about embeddings, final boundaries, full-model speed, SLA, unseen-source generalization or all codecs. Human development16 is previously exposed. No changes to historical decoder or production.'}
    write(out / 'completion.json', completion)
    print(json.dumps(completion), flush=True)
    if errors:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
