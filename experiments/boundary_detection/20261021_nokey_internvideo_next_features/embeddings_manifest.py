"""Inventory of every embedding / feature file produced in this folder -> EMBEDDINGS.csv.

    python embeddings_manifest.py         (any env with numpy)

One row per .npz under runs/*/features/ and the derived per-second curve files. Columns: path, video,
dish, kind, model, arrays (name=shape:dtype), seconds, sha256, identical_to (first file with the same
bytes; LFS stores identical files once). Read-only on the data.
"""
import csv
import hashlib
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
KINDS = {
    'ivn_large_224_centred4s_1fps': ('InternVideo-Next Large per-second vectors (centre frame, 4 s clip mean)', 'revliter/internvideo_next_large_p14_res224_f16@b14495944fe8'),
    'ivn_large_variants_1fps': ('InternVideo-Next pre-pooling variants (layers 8-24, 2x2/4x4 grids, pooled 768-d, patch-change scores)', 'revliter/internvideo_next_large_p14_res224_f16@b14495944fe8'),
    'features_': ('21 standardised change curves for learned fusion (IVN/Gemma/CLIP/HSV x 5 windows + motion)', 'derived (no model call)'),
    'curves_': ('5 standardised change curves for score fusion', 'derived (no model call)'),
}


def sha(p):
    h = hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda: f.read(1 << 22), b''):
            h.update(b)
    return h.hexdigest()


def main():
    with (ROOT / 'Dataset/manifest.csv').open(encoding='utf-8', newline='') as f:
        dish = {r['video_id']: r['dish'] for r in csv.DictReader(f)}
    files = sorted(list(HERE.glob('runs/*/features/*.npz')) + list(HERE.glob('runs/*/features_*.npz')) + list(HERE.glob('runs/*/curves_*.npz')))
    rows, first = [], {}
    for p in files:
        name = p.name
        vid = next((part for part in name.replace('features_', '').replace('curves_', '').split('.') if part.startswith('sha256-')), '')
        kind_key = next(k for k in KINDS if k in name)
        with np.load(p) as d:
            arrays = ';'.join(f'{k}={"x".join(map(str, d[k].shape))}:{d[k].dtype}' for k in d.files)
            n = next((d[k].shape[0] for k in d.files if d[k].ndim >= 1), 0)
        digest = sha(p)
        rows.append(dict(path=p.relative_to(ROOT).as_posix(), video_id=vid, dish=dish.get(vid, ''), kind=KINDS[kind_key][0], model=KINDS[kind_key][1],
                         arrays=arrays, seconds=n, bytes=p.stat().st_size, sha256=digest, identical_to=first.get(digest, '')))
        first.setdefault(digest, p.relative_to(ROOT).as_posix())
    with (HERE / 'EMBEDDINGS.csv').open('w', encoding='utf-8', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    uniq = sum(r['bytes'] for r in rows if not r['identical_to'])
    print(f'{len(rows)} files, {sum(r["bytes"] for r in rows) / 2**20:.1f} MiB on disk, {uniq / 2**20:.1f} MiB unique')


if __name__ == '__main__':
    main()
