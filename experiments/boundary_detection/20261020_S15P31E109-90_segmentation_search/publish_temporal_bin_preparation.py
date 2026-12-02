"""Publish only completed label-free temporal-bin preparation with actual logs."""
from datetime import datetime,timezone
import json
import subprocess
from search import HERE,ROOT,sha,dump


def main():
    out=HERE/'feature_sets/20261021_projected_temporal_bins_v1';target=out/'publication_validation.json';assert not target.exists()
    actual_path=HERE/'pipeline_receipts/20261021_temporal_bin_prep.json';actual=json.loads(actual_path.read_text())
    assert actual['status']=='passed_preparation_only' and len(actual['steps'])==3 and all(s['exit_code']==0 for s in actual['steps'])
    assert [s['name'] for s in actual['steps']]==['tests','derive','verify']
    assert all(sha(HERE/n)==h for n,h in actual['source_hashes'].items())
    for step in actual['steps']:
        for field in ['stdout','stderr']:assert sha(HERE/step[field])==step[field+'_sha256']
    assert 'Ran 3 tests' in (HERE/actual['steps'][0]['stderr']).read_text()
    p=json.loads((out/'protocol.json').read_text());v=json.loads((out/'validation.json').read_text());ind=json.loads((out/'independent_validation.json').read_text())
    assert v['status']==ind['status']=='passed_preparation_only' and not any(r['detector_benchmark_run'] for r in [p,v,ind])
    assert p['execution_code_commit']==actual['execution_code_commit']
    for proof in [p,ind]:assert all(sha(HERE/n)==h for n,h in proof['source_hashes'].items())
    assert all(sha(out/n)==h for n,h in ind['input_hashes'].items())
    assert ind['frames']==v['frames']==17762 and ind['feature_values_independently_recomputed']==v['feature_values']
    assert (ind['videos'],ind['normalizers_independently_checked'],ind['scalar_fsum_samples'])==(32,96,2592)
    assert ind['maximum_float32_absolute_error']<=1e-7 and sha(out/'scalar_samples.json')==ind['scalar_samples_sha256']
    records=json.loads((out/'receipts.json').read_text());assert set(records)==set(ind['cache_sha256'])
    for vid,r in records.items():assert sha(ROOT/r['source'])==r['sha256']==ind['cache_sha256'][vid]
    parent=HERE/'feature_sets'/p['source_feature_set'];assert sha(parent/'publication_validation.json')==p['source_publication_sha256']
    assert all(sha(parent/n)==h for n,h in p['source_metadata_hashes'].items())
    assert all(sha(ROOT/r['source'])==r['sha256'] for r in p['source_records'].values())
    text=f'''# Signed temporal-bin preparation passed

All32videos/17762native2fpsframes were transformed from the approved projected
DINO cache. Three signed,locally centered time bins at half-widths1/2/4seconds
retain short local appearance changes. Positioned/sorted dimensions1536;
projected-global96. Constant edge extension preserves timestamps and bin widths.

Independent sparse cell-overlap/edge-extension weights and separate normalization
recomputed all{ind['feature_values_independently_recomputed']}coordinates. All96
normalizers,{ind['sparse_overlap_rows_checked']}overlap rows,2592scalar-fsum samples
and3unit tests passed. Maximum absolute float32 disagreement:
{ind['maximum_float32_absolute_error']:.17g}. Actual immutable execution logs are
linked in the publication receipt;source/parent/cache hashes were rechecked.

No human labels,decoder frames for new features,encoder forwards,trainable heads
or paid API calls. Historical source encoder usage remains linked separately.
Local NPZ caches are regenerable. Offline symmetric context needs up to4seconds
lookahead;this is not a causal controller or semantic action recognition.

This is feature preparation only,no new detector grid,F1 or completed run count.
W56 observed conditional F153.6408% remains the published point high and the
primary one-second85%goal is unmet. A subsequent reference bank/anchor adapter
and frozen detector protocol still require their own independent verification.
See [fixed protocol](../../TEMPORAL_BIN_PROTOCOL.md).
'''
    (out/'README.md').write_text(text,encoding='utf-8')
    names=['protocol.json','validation.json','independent_validation.json','receipts.json','normalizers.json','scalar_samples.json','README.md']
    dump(target,dict(status='passed',completed_detector_benchmark=False,created_utc=datetime.now(timezone.utc).isoformat(),
        execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        finalizer_sha256=sha(HERE/'publish_temporal_bin_preparation.py'),hashes={n:sha(out/n) for n in names},
        actual_pipeline_receipt_sha256=sha(actual_path),source_encoder_usage=p['source_encoder_usage'],
        frames=17762,feature_values_independently_recomputed=ind['feature_values_independently_recomputed'],
        new_decoded_frames=0,new_encoder_forwards=0,new_trainable_heads=0,paid_calls=0,
        scope='Verified label-free feature preparation only;no detector performance or human annotation claim.'))
    print('passed_feature_preparation_only',flush=True)


if __name__=='__main__':main()
