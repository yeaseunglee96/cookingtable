"""Validate the experiment index, relocation aliases and optional pre-move evidence hashes."""
import argparse
import csv
import hashlib
import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from path_support import resolve_path
ROOT = Path(__file__).resolve().parents[2]
FAMILIES = {'boundary_detection', 'frame_sampling', 'image_packing', 'preprocessing', 'review_loop', 'archive'}
# Preserve the pre-weekend inventory while allowing new experiments to be added.
# A fixed row count rejected every valid addition and did not detect ID replacement.
REQUIRED_EXISTING_IDS = frozenset('''
all_methods_20261013 s1_five_methods_20261013 steak_roi_embeddings_20261013
temporal_structure fixed_camera_pilot hs_v_ablation pan_full_hsv fc06_budget_diagnosis
feature_statistics 1080p_packing_20261013 480p_pack4_vs8_20261012
lfs_packing_benchmark_20261012 qhd4_native_20261012 luna_packing_integrated_20261012
preprocessing_benchmark gpu_resident_diff bulgogi_luna bulgogi_tracked
single_video_review_loop_fc06 single_video_review_loop_fc06_session_luna
youtube_smoke bulgogi_smoke bulgogi_continuous lfs_1fps_luna_20261012
lfs_cooking_only_20261012 lfs_transition_windows_20261012 visual_action_annotations
legacy continuous_candidates fixed_camera_collection methodology_review
project_analysis recipe_schema_v1 db_usage_audit label_review_db_audit session_handoff
20261013_S15P31E109-19_s1_two_window
'''.split())
def validate_existing_ids(ids):
    missing = REQUIRED_EXISTING_IDS - ids
    if missing: raise ValueError('Existing experiment/support IDs are missing: ' + ', '.join(sorted(missing)))
def load_index():
    with (ROOT / 'experiments/index.csv').open(encoding='utf-8-sig', newline='') as stream:
        return list(csv.DictReader(stream))
def validate(snapshot=None):
    rows = load_index()
    ids = {row['id'] for row in rows}
    if len(ids) != len(rows) or len({row['path'] for row in rows}) != len(rows): raise ValueError('Duplicate index ID/path')
    validate_existing_ids(ids)
    for row in rows:
        folder = (ROOT / row['path']).resolve()
        if not folder.is_relative_to(ROOT) or not folder.is_dir(): raise ValueError('Missing/outside index folder: ' + row['path'])
        if row['kind'] == 'experiment' and row['family'] not in FAMILIES: raise ValueError('Unexpected experiment family')
        if row['kind'] == 'experiment' and Path(row['path']).parts[:2] != ('experiments', row['family']): raise ValueError('Experiment outside its family folder')
        if row['report_path'] and not (ROOT / row['report_path']).is_file(): raise ValueError('Missing primary report')
        if any(dependency not in ids for dependency in row['depends_on'].split(';') if dependency): raise ValueError('Unknown dependency')
        if '/reference_labels/' in row['path'] and 'not_human_gt' not in row['reference_status']: raise ValueError('Machine draft treated as human ground truth')
    # Ignored pre-migration caches may remain on a contributor's disk. Validate
    # repository content rather than treating those local caches as new folders.
    tracked = subprocess.check_output(['git', 'ls-files', '-z', '--', 'experiments'], cwd=ROOT).decode('utf-8').split('\0')
    actual = {Path(p).parts[1] for p in tracked if len(Path(p).parts) > 2}
    if actual != FAMILIES: raise ValueError('Unexpected experiments top-level folders: ' + repr(actual))
    aliases = json.loads((ROOT / 'tools/dataset/legacy_paths.json').read_text(encoding='utf8'))
    # Videos removed from the manifest (e.g. the retired video/TRASH archive) keep
    # their aliases as provenance for historical receipts; only live targets must exist.
    with (ROOT / 'video/manifest.csv').open(encoding='utf-8-sig', newline='') as stream:
        registered = {record['path'] for record in csv.DictReader(stream)}
    for old, new in aliases.items():
        retired = new.startswith('video/') and Path(new).suffix.lower() in ('.mp4', '.mov', '.webm') and new not in registered
        if not retired and not Path(resolve_path(old)).exists(): raise ValueError('Broken relocation alias: ' + old)
    count = 0
    if snapshot:
        data = json.loads(Path(snapshot).read_text(encoding='utf8'))
        def check(entry):
            old, expected = entry
            target = Path(resolve_path(old))
            with target.open('rb') as stream: actual = hashlib.file_digest(stream, 'sha256').hexdigest()
            if actual != expected: raise ValueError('Evidence content changed: ' + old)
        with ThreadPoolExecutor(max_workers=24) as pool: list(pool.map(check, data['evidence'].items()))
        count = len(data['evidence'])
    return {'index_rows': len(rows), 'families': len(FAMILIES), 'aliases': len(aliases), 'evidence_files_verified': count}
if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--snapshot', type=Path, help='Local pre-move evidence hash snapshot')
    print(validate(parser.parse_args().snapshot))
