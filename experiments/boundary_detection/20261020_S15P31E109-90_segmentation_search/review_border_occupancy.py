"""Fixed legacy cases: inspect raw192px frames beside numerical mask overlays."""
import hashlib
import json
from pathlib import Path
import subprocess
import time
import cv2
import numpy as np
from PIL import Image, ImageDraw
from border_occupancy import mask_families, morphology, border_components, describe, FAMILIES
from border_occupancy_features import frames
from search import HERE, ROOT, dump, sha

CASES = [
    ('03c4a9ca683f', 83., 'legacy_stir_start'),
    ('6ab41cfcdba4', 120.071, 'legacy_chopped_addition'),
    ('ca2f567d41c9', 198.375, 'legacy_upper_right_approach'),
]


def main():
    start = time.perf_counter()
    cache = HERE/'feature_sets/20261020_border_occupancy_4fps_v1'
    target = HERE/'diagnostics/20261020_border_occupancy_visual_v1'
    protocol = json.loads((cache/'protocol.json').read_text(encoding='utf-8'))
    audit = json.loads((cache/'independent_validation.json').read_text(encoding='utf-8'))
    assert audit['status'] == 'passed'
    target.mkdir(exist_ok=False)
    cfg = protocol['config'];cv2.setNumThreads(1)
    source_hashes = {n: sha(HERE/n) for n in ['review_border_occupancy.py', 'border_occupancy.py', 'border_occupancy_features.py', 'search.py']}
    media = {r['id']: r for r in protocol['inputs']}
    receipts = json.loads((cache/'receipts.json').read_text(encoding='utf-8'))
    result = dict(status='running', execution_code_commit=subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
        source_hashes=source_hashes, cases=CASES, offsets_seconds=[-2, -1, 0, 1, 2], rows=[],
        independent_validation_sha256=sha(cache/'independent_validation.json'), new_model_forwards=0, paid_calls=0,
        detector_benchmark_complete=False,
        scope='Five fixed times at three already-reviewed legacy cases;not selected by new cue values. Raw192px frame and heuristic mask overlay,not semantic accuracy or exhaustive review. Green=border-connected retained region,yellow=other mask pixels. Full three-video hash/EMA replay is extra decoding,not neural inference.')
    dump(target/'receipt.json', result)
    for video_id, center, name in CASES:
        row = receipts[video_id]
        assert sha(ROOT/row['source']) == row['sha256']
        with np.load(ROOT/row['source']) as data:
            values = data['occupancy'];hashes = data['frame_sha256']
        indices = [round((center+d)*cfg['fps']) for d in [-2, -1, 0, 1, 2]]
        chosen = {};background = None;count = 0
        for index, frame in enumerate(frames(media[video_id], target, cfg, 'review')):
            assert index < len(hashes) and hashlib.sha256(frame.tobytes()).hexdigest() == hashes[index]
            masks, following = mask_families(frame, background, cfg['fps'], cfg['background_seconds'])
            if index in indices:
                vector, _ = describe(frame, background, cfg['fps'], cfg['background_seconds'])
                np.testing.assert_array_equal(vector, values[index])
                panels = [Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))]
                for mask in masks:
                    clean = morphology(mask);selected = border_components(clean)
                    overlay = frame[:, :, ::-1].astype(np.float64).copy()
                    overlay[clean] = .35*overlay[clean]+.65*np.array([255, 220, 0])
                    overlay[selected] = .35*overlay[selected]+.65*np.array([0, 255, 100])
                    panels.append(Image.fromarray(np.round(overlay).astype(np.uint8)))
                chosen[index] = panels
            background = following;count += 1
        assert count == row['samples'] and len(chosen) == 5
        tile_w, tile_h = 384, 288
        sheet = Image.new('RGB', (4*tile_w, 42+5*tile_h), 'white');draw = ImageDraw.Draw(sheet)
        draw.text((8, 6), f'{video_id} / {name} / original192px; overlays are numerical masks, not verified hands/tools', fill='black')
        draw.text((8, 22), 'Green=retained border-connected mask; yellow=other mask. Columns: raw | warm | chroma_box | background_difference', fill='black')
        for i, index in enumerate(indices):
            for j, panel in enumerate(chosen[index]):
                y = 42+i*tile_h
                sheet.paste(panel.resize((tile_w, 216)), (j*tile_w, y+24))
                draw.text((j*tile_w+8, y+4), f't={index/cfg["fps"]:.2f}s / '+(['raw']+FAMILIES)[j], fill='black')
                if j:
                    q = values[index, (j-1)*4:j*4]
                    draw.text((j*tile_w+8, y+246), 'area/border/center/depth: '+','.join(f'{x:.3f}' for x in q), fill='black')
        path = target/(name+'.jpg');sheet.save(path, quality=92)
        result['rows'].append(dict(video_id=video_id, case=name, indices=indices,
            times=[i/cfg['fps'] for i in indices], selected_vectors=values[indices].tolist(),
            all_frames_replayed=count, selected_feature_vectors_exact=True,
            sheet=path.relative_to(ROOT).as_posix(), sha256=sha(path)))
        dump(target/'receipt.json', result)
    assert all(sha(HERE/n) == h for n, h in source_hashes.items())
    result.update(status='passed_pending_visual_inspection', elapsed_seconds=time.perf_counter()-start,
                  new_decoded_frames=sum(r['all_frames_replayed'] for r in result['rows']))
    dump(target/'receipt.json', result)
    print(json.dumps(result), flush=True)


if __name__ == '__main__':
    main()
