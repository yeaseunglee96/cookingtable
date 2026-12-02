"""Publish verified motion-gated features only;no segmentation run is completed."""
from datetime import datetime, timezone
from pathlib import Path
import subprocess
from motion_appearance_sources import MotionAppearanceSources, read
from search import HERE, ROOT, sha, dump


def main():
    folder = HERE/'feature_sets/20261021_motion_gated_appearance_v1'
    target = folder/'publication_validation.json';assert not target.exists()
    pipeline_path = HERE/'pipeline_receipts/20261021_motion_appearance_preparation_v1.json'
    pipeline = read(pipeline_path)
    assert pipeline['status'] == 'passed_derivation_and_replay_only' and len(pipeline['completed_steps']) == 2
    assert [r['name'] for r in pipeline['completed_steps']] == ['derive', 'replay']
    assert all(sha(HERE/n) == h for n, h in pipeline['source_hashes'].items())
    for step in pipeline['completed_steps']:
        assert step['exit_code'] == 0
        for key in ['stdout', 'stderr']:assert sha(HERE/step[key]) == step[key+'_sha256']
    inputs = MotionAppearanceSources();p = read(folder/'protocol.json');v = read(folder/'validation.json')
    ind = read(folder/'independent_validation.json');records = read(folder/'receipts.json')
    assert inputs.receipt == p['source_receipt'] == pipeline['source_receipt']
    assert v['status'] == 'native_derivation_passed_separate_replay_pending' and ind['status'] == 'passed_feature_replay_only'
    assert v['native_frames'] == ind['frames'] == 35524 and v['videos'] == ind['videos'] == len(records) == 32
    assert v['coordinates_independently_compared'] == ind['saved_coordinates_checked'] == 90941440
    assert v['maximum_float64_error'] <= 1e-9 and v['maximum_float32_serialization_error'] <= 1e-6
    assert ind['maximum_float32_error'] <= 1e-6 and ind['maximum_active_quiet_conservation_error'] <= 1e-6
    assert ind['actual_time_arrays_checked'] and len(read(folder/'replay_checks.json')) == 32
    assert p['label_inputs'] == p['new_encoder_forwards'] == p['new_trainable_heads'] == p['paid_calls'] == 0
    assert not p['detector_metrics_computed']
    for proof in [p, v, ind]:assert all(sha(HERE/n) == h for n, h in proof['source_hashes'].items())
    for key in ['input_hashes', 'outputs']:assert all(sha(folder/n) == h for n, h in ind[key].items())
    assert set(records) == set(inputs.items) and all(sha(ROOT/r['source']) == r['sha256'] for r in records.values())
    text = ['# Verified fixed motion-gated appearance;feature preparation only', '',
            'Same32original videos,35524native4fps targets,held2fps frozen projected DINO. Active512,quiet512,paired1024,and matched content512 views. Exact letterbox/motion-cell area map;no new encoder/head/API or labels. Active/quiet gates are geometric approximations,not hand/object masks.', '',
            'All90941440coordinates checked during derivation and independently replayed in a separate process from published source caches;actual cached nominal time arrays verified. Source/cache/media hashes unchanged. This replay does not independently decode original video or validate physical flow semantics. Original DINO encoder usage is linked in protocol provenance.', '',
            'NPZ caches are local/regenerable. No detector grid,accuracy,F1,IoU,85%achievement or human review is established. Later detector input preparation and original-scene review remain required. Human times and density remain unchanged.', '']
    path = folder/'README.md';assert not path.exists();path.write_bytes(('\n'.join(text)).encode())
    names = ['protocol.json', 'receipts.json', 'validation.json', 'independent_validation.json', 'replay_checks.json', 'README.md']
    dump(target, dict(status='passed_preparation_only', completed_utc=datetime.now(timezone.utc).isoformat(),
         execution_code_commit=subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
         publisher_sha256=sha(Path(__file__)), actual_pipeline_receipt_sha256=sha(pipeline_path),
         hashes={n: sha(folder/n) for n in names}, local_cache_manifest=records, videos=32, native_frames=35524,
         saved_coordinates_independently_replayed=90941440, completed_detector_benchmark=False, detector_metrics_computed=False,
         label_inputs=0, new_encoder_forwards=0, new_trainable_heads=0, paid_calls=0))


if __name__ == '__main__':main()
