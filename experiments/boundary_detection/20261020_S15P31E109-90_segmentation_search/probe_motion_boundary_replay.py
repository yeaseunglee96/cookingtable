"""Label-blind first-video pilot of separate motion-feature replay verification."""
from datetime import datetime,timezone
import json
import subprocess
import cv2
from search import HERE,ROOT,sha,dump
from verify_motion_boundary_native import verify_one


def main():
    out=HERE/'diagnostics/20261021_motion_replay_pilot_v1';out.mkdir(exist_ok=False);logs=out/'decoder_logs';logs.mkdir()
    folder=HERE/'feature_sets/20261021_classical_motion_boundaries_v1';protocol=json.loads((folder/'protocol.json').read_text())
    assert not protocol['detector_metrics_computed'] and protocol['label_inputs']==0
    assert all(sha(HERE/n)==h for n,h in protocol['source_hashes'].items())
    vid=min(i['id'] for i in protocol['inputs']);media=next(i for i in protocol['inputs'] if i['id']==vid)
    records=json.loads((folder/'receipts.json').read_text());record=records[vid]
    names=['probe_motion_boundary_replay.py','verify_motion_boundary_native.py','motion_boundary_features.py','independent_motion_boundary_features.py','MOTION_BOUNDARY_FEATURE_PROTOCOL.md']
    for name in names:
        relative=(HERE/name).relative_to(ROOT).as_posix();assert subprocess.check_output(['git','rev-parse','HEAD:'+relative],cwd=ROOT).strip()==subprocess.check_output(['git','hash-object',relative],cwd=ROOT).strip(),'Commit verifier before actual pilot'
    dump(out/'completed_native_record_snapshot.json',record);cv2.setNumThreads(1)
    summary,rows=verify_one(media,record,logs);assert len(rows)==3
    dump(out/'native_cache_check.json',summary);dump(out/'sample_replay_checks.json',rows)
    proof=dict(status='passed_verifier_preparation_only',created_utc=datetime.now(timezone.utc).isoformat(),execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        source_hashes={n:sha(HERE/n) for n in names},native_protocol_sha256=sha(folder/'protocol.json'),video_id=vid,
        native_cache_sha256=record['sha256'],sample_cache_sha256=record['sample_sha256'],native_frames_checked=record['samples'],
        original_gray_pairs_exact=3,flow_arrays_exact=3,serialized_descriptor_arrays_exact=3,
        maximum_independent_float64_error=max(r['maximum_independent_float64_error'] for r in rows),maximum_serialization_error=max(r['maximum_serialization_error'] for r in rows),
        outputs={n:sha(out/n) for n in ['completed_native_record_snapshot.json','native_cache_check.json','sample_replay_checks.json']},
        detector_metrics_computed=False,paid_calls=0,scope='First media ID chosen without labels/performance;one completed immutable native cache only. Tests separate original-video sample decoder and flow/descriptor verifier. Does not certify all32videos or any detector score.')
    dump(out/'receipt.json',proof);print(json.dumps({k:v for k,v in proof.items() if k not in ['source_hashes','outputs','scope']}),flush=True)


if __name__=='__main__':main()
