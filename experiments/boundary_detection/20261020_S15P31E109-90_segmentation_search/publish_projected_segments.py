"""Bind the actual successful preparation logs and independently checked inputs."""
from datetime import datetime, timezone
import json
import subprocess
from search import HERE, ROOT, sha, dump


def main():
    out=HERE/'diagnostics/20261021_projected_segments_v1'
    target=out/'preparation_publication_validation.json'
    assert not target.exists(), 'Never overwrite a publication receipt'
    p=json.loads((out/'protocol.json').read_text())
    r=json.loads((out/'receipt.json').read_text())
    log=HERE/'pipeline_receipts/20261021_projected_segments_prep.json'
    actual=json.loads(log.read_text())
    assert actual['status']==r['status']=='passed_preparation_only' and actual['exit_code']==0
    assert actual['execution_code_commit']==p['execution_code_commit']
    assert actual['source_hashes']==p['source_hashes']==r['source_hashes']
    assert all(sha(HERE/n)==h for n,h in r['source_hashes'].items())
    assert sha(HERE/actual['stdout'])==actual['stdout_sha256']
    assert sha(HERE/actual['stderr'])==actual['stderr_sha256']
    assert sha(out/'protocol.json')==r['protocol_sha256']
    assert all(sha(out/n)==h for n,h in r['outputs'].items())
    assert (r['views'],r['normalizers_independently_checked'],r['whole_banks'],
            r['ordered_banks'],r['reference_pools'],r['diagnostic_intervals'],r['energy_checks'])==(3,96,288,288,384,288,1728)
    assert r['maximum_absolute_error']<2e-10 and not r['detector_benchmark_run']
    cfg=p['config']; views=json.loads((out/'inputs.json').read_text())
    for view,record in views.items():
        folder=HERE/'feature_sets'/record['feature_set']
        assert view==record['view']
        assert sha(folder/'publication_validation.json')==record['publication_sha256']
        assert all(sha(folder/n)==h for n,h in record['metadata_hashes'].items())
        assert all(sha(ROOT/v['source'])==v['sha256'] for v in record['records'].values())
    for item in p['media_and_gt_inputs']:
        assert sha(ROOT/item['label'])==item['label_sha256']
        assert sha(ROOT/item['video'])==item['video_sha256']
    # The archived anchors are stored in this immutable curve file, not rebuilt.
    old=json.loads((HERE/'runs/20261020_wave55_segment_paths32/protocol.json').read_text())
    source=HERE/'runs'/cfg['score_archive_run']
    assert sha(source/'calibration_curves.jsonl.gz')==old['score_archive']['curves_sha256']
    assert sha(source/'protocol.json')==old['score_archive']['protocol_sha256']
    assert old['inputs']==p['media_and_gt_inputs'] and old['fold_by_video']==p['fold_by_video']
    parent=HERE/'feature_sets'/cfg['feature_set']/'publication_validation.json'
    usage=json.loads(parent.read_text())['source_encoder_usage']
    text=f'''# Projected segment inputs: preparation passed

All three frozen views (positioned512, sorted512, global_projected32) passed
independent cell-overlap checks for96whole-video normalizers,288whole-segment
and288ordered-half training banks, and384reference pools. Original human451
segments/419boundaries, four folds and archived anchors are unchanged.

Across288fixed short beginning/middle/end intervals,1728query/reference energy
checks used independent weighted SciPy squared distances. Maximum absolute
disagreement: {r['maximum_absolute_error']:.17g}. These are sampled interval
energy checks, not exhaustive future decoder-table verification.

Actual run: `{actual['execution_code_commit']}`, successful exit0 with immutable
stdout/stderr and source hashes in the linked pipeline receipt. Source cache
provenance and all original labels/media were hash checked again at publication.

No detector grid/predictions/F1 were evaluated. The55completed detector runs and
observed conditional F153.32% remain unchanged; primary1s85% target is unmet.
The next detector search may compare these views with the existing global path
decoder; each new grid still needs its own prelaunch and postrun verification.
No new decoder frames, encoder inference, trainable head, or paid API calls.
Historical encoder usage is retained separately in the publication receipt.

See [fixed protocol](../../PROJECTED_SEGMENT_PROTOCOL.md), [input audit](receipt.json)
and [actual execution](../../pipeline_receipts/20261021_projected_segments_prep.json).
Training reference-label reuse and repeated development exposure remain explicit.
Tile-list permutation invariance is not image invariance or semantic recognition.
'''
    (out/'README.md').write_text(text,encoding='utf-8')
    names=['protocol.json','receipt.json','inputs.json','interval_samples.json','README.md']
    dump(target,dict(status='passed_preparation_only',detector_benchmark_run=False,
        created_utc=datetime.now(timezone.utc).isoformat(),
        execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        finalizer_sha256=sha(HERE/'publish_projected_segments.py'),
        hashes={n:sha(out/n) for n in names},actual_pipeline_receipt_sha256=sha(log),
        archived_anchor_curve_sha256=old['score_archive']['curves_sha256'],
        source_encoder_usage=usage,new_decoded_frames=0,new_encoder_forwards=0,
        new_trainable_heads=0,paid_calls=0,scope='Preparation only; no detector performance claim.'))
    print('passed_preparation_only',flush=True)


if __name__=='__main__':main()
