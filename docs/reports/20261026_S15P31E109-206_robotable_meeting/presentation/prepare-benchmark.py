"""Snapshot existing benchmark coordinates; extract presentation frames, without model calls."""
from pathlib import Path
import csv, hashlib, io, json, re, subprocess
import numpy as np

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
BASE = HERE.parent
SHEETS = ROOT / 'experiments/boundary_detection/20261020_s1bench_unified/references/spreadsheet'
BENCH = ROOT / 'experiments/boundary_detection/20261021_nokey_internvideo_next_features'
PILOT = ROOT / 'experiments/frame_sampling/20261022_S15P31E109-135_real_confirm_end'
FFMPEG = Path('C:/Users/SSAFY/Desktop/video-tools/python-packages/imageio_ffmpeg/binaries/ffmpeg-win-x86_64-v7.1.exe')
ASSETS = HERE / 'assets'
ASSETS.mkdir(exist_ok=True)
sources = {}
media_hashes = {}

def digest(b): return hashlib.sha256(b).hexdigest()
def raw(p):
    p = Path(p)
    b = p.read_bytes()
    entry = {'sha256': digest(b), 'bytes': len(b)}
    if b.startswith(b'version https://git-lfs.github.com/spec/v1'):
        oid = re.search(rb'oid sha256:([0-9a-f]+)', b)[1].decode()
        obj = ROOT / '.git/lfs/objects' / oid[:2] / oid[2:4] / oid
        b = obj.read_bytes()
        assert digest(b) == oid
        entry.update(lfs_oid=oid, resolved_bytes=len(b))
    sources[p.relative_to(ROOT).as_posix()] = entry
    return b
def load(p): return json.loads(raw(p).decode('utf-8-sig'))
def rows(p):
    return [dict(start_s=float(r['start_s']), end_s=float(r['end_s']), label=r['label'])
            for r in csv.DictReader(io.StringIO(raw(p).decode('utf-8-sig')))]
def frame(oid, t):
    media = next((ROOT / 'video').rglob('*'+oid+'.mp4'))
    assert media.stat().st_size > 1000
    if media not in media_hashes:
        with media.open('rb') as stream: media_hashes[media] = hashlib.file_digest(stream,'sha256').hexdigest()
        assert media_hashes[media].startswith(oid)
    name = f'{oid}_{t:03d}.jpg'
    dest = ASSETS / name
    # Preserve original timestamps with -copyts. Decode the first frame at/after the requested time.
    cmd = [str(FFMPEG), '-hide_banner', '-nostdin', '-y', '-ss', str(t), '-copyts', '-i', str(media),
           '-an', '-vf', 'scale=640:-2,showinfo', '-frames:v', '1', '-fps_mode', 'passthrough', '-q:v', '3', str(dest)]
    run = subprocess.run(cmd, capture_output=True, encoding='utf-8', errors='replace')
    assert run.returncode == 0, run.stderr[-2000:]
    pts = re.search(r'pts_time:([0-9.]+)', run.stderr)
    assert pts, run.stderr[-2000:]
    actual = float(pts[1]); assert t <= actual < t+.1, (t, actual)
    return dict(requested_s=t, actual_s=actual, asset='assets/'+name, sha256=digest(dest.read_bytes()),
                media_path=media.relative_to(ROOT).as_posix(), media_sha256=media_hashes[media], command=cmd)

company = rows(SHEETS/'labels/토마토_파스타2__237df28acd31.csv')
personal_path = ROOT/'Dataset/annotations/sha256-237df28acd31/labels_진미리.csv'
personal = rows(personal_path)
review_path = personal_path.with_suffix('.json')
review = load(review_path)['videos'][0]['annotation']['segments']
assert all(s.get('reviewed') is True for s in review if s['end_s']>76 and s['start_s']<175)
candidates = load(BENCH/'runs/20261022_learned_fusion_v1/candidates/sha256-237df28acd31.json')
curves = np.load(io.BytesIO(raw(BENCH/'runs/20261022_fusion_v1/curves_sha256-237df28acd31.npz')))
raw(BENCH/'report/make_figures.py')
raw(BENCH/'report/figures/fig13_timeline_pasta2.svg')
raw(BENCH/'fusion.py')
bulgogi = load(PILOT/'runs/20261022_bulgogi3/result.json')
oldreads = load(ROOT/'experiments/frame_sampling/20261020_S15P31E109-100_real_gemini_pilot/runs/20261020_v1/reads.json')
raw(PILOT/'procedure.mjs'); raw(PILOT/'README.md')
bulgogi_labels = rows(SHEETS/'labels/불고기3__42eb79bb7b8d.csv')

evidence = dict(task='S15P31E109-206', scope='Existing benchmark display snapshot, no model calls, no label changes. Frame extraction only.',
    sources=sources,
    pasta=dict(video_oid=candidates['oid'], duration_s=candidates['duration_decoded_s'],
        company=company, personal=personal,
        personal_review=dict(path=review_path.relative_to(ROOT).as_posix(), segment_flags=[dict(start_s=s['start_s'],end_s=s['end_s'],reviewed=s.get('reviewed'),ai_origin=s.get('ai_origin')) for s in review]),
        company_review='Company spreadsheet; author/review procedure not recorded; not a quality ranking.',
        predictions={k:candidates['methods'][k]['4'] for k in ['fuse_ivn','ptt_rbf_pelt_budget','learn_gbm']},
        budget_per_min=4, curve=dict(name='IVN window change, w=2s', times_s=list(range(140,181)), values=curves['ivn'][140:181].tolist(),
        units='Per-video median/MAD standardized and clipped [-3,10]; not probability.'),
        frames_repeat=[frame('237df28acd31',t) for t in [82,104,116]],
        frames_short=[frame('237df28acd31',t) for t in [154,160,170]]),
    bulgogi=dict(video_id=bulgogi['video_id'], labels=bulgogi_labels, result=bulgogi['real'],
        readings={k:v for k,v in oldreads.items() if float(k)<=12},
        frames=[frame('42eb79bb7b8d',t) for t in [6,8,9]],
        source_review='Company spreadsheet; review process not recorded. Historical model reads, not new annotations.',
        interpretation='B overrides read at 8s to preheating before subdivision; A boundaries 6.5/8.5s disappear in B. Company starts 2/6/8s; one-to-one tolerance can move matched pairs, so no invented semantic matching pair.'),
    limitations=['Company and personal labels are separate references, not consensus or quality ranks.',
        'A label difference alone does not prove which label is correct. No new annotation or human review.',
        'IVN historic development benchmark is separate from latest AI100; no combined performance claim.',
        'Short-case selection budget and gaps are historical conditions; no causal ablation of their individual effects.',
        'Frames are fresh extracts with actual PTS; historical graph/label coordinates remain unchanged.'])
(BASE/'label_benchmark_evidence.json').write_text(json.dumps(evidence,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print('Snapshot ready: 9 frames, existing labels/predictions/curve, source hashes and review flags preserved.')
