"""Bind label-free projected tile caches to actual tests/derivation/audit logs."""
from datetime import datetime,timezone
import json
from pathlib import Path
import subprocess
import numpy as np
from search import HERE,ROOT,sha,dump
from derive_projected_tile_states import NAME


def read(path):return json.loads(path.read_text(encoding='utf-8'))


def main():
    folder=HERE/'feature_sets'/NAME;target=folder/'publication_validation.json';assert not target.exists()
    p=read(folder/'protocol.json');v=read(folder/'validation.json');audit=read(folder/'independent_validation.json');records=read(folder/'receipts.json')
    assert v['status']==audit['status']=='passed' and v['videos']==audit['videos']==len(records)==32 and v['frames']==audit['frames']==17762
    assert audit['feature_values_independently_recomputed']==18756672 and audit['scalar_dot_samples']==768 and audit['maximum_serialization_error']<=3e-7
    assert p['label_inputs']==p['new_decoded_frames']==p['new_encoder_forwards']==p['new_trainable_heads']==p['paid_calls']==0 and not v['detector_benchmark_run'] and not audit['detector_benchmark_run']
    assert all(sha(HERE/n)==h for n,h in p['source_hashes'].items()) and all(sha(HERE/n)==h for n,h in audit['source_hashes'].items())
    assert all(sha(folder/n)==h for n,h in audit['input_hashes'].items())
    for vid,r in records.items():assert sha(ROOT/r['source'])==r['sha256']==audit['cache_sha256'][vid]
    source=HERE/'feature_sets'/p['source_feature_set'];assert sha(source/'publication_validation.json')==p['source_publication_sha256'] and read(source/'publication_validation.json')['status']=='passed'
    assert all(sha(source/n)==h for n,h in p['source_metadata_hashes'].items())
    wrapper_path=HERE/'pipeline_receipts/20261020_projected_tile_prep.json';wrapper=read(wrapper_path)
    assert wrapper['status']=='passed_preparation_only' and len(wrapper['steps'])==3 and all(s['exit_code']==0 for s in wrapper['steps'])
    assert all(sha(HERE/n)==h for n,h in wrapper['source_hashes'].items())
    for step in wrapper['steps']:
        for field in ['stdout','stderr']:assert sha(HERE/step[field])==step[field+'_sha256']
    assert 'Ran 3 tests' in (HERE/wrapper['steps'][0]['stderr']).read_text()
    for r in records.values():
        with np.load(ROOT/r['source']) as arrays:
            assert set(arrays.files)=={'times','positioned','sorted','global_projected'}
            np.testing.assert_array_equal(arrays['times'],np.arange(r['samples'])/2)
    names=['protocol.json','validation.json','independent_validation.json','receipts.json','projection_matrix.csv','README.md']
    proof=dict(status='passed',completed_detector_benchmark=False,created_utc=datetime.now(timezone.utc).isoformat(),execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),finalizer_sha256=sha(Path(__file__)),hashes={n:sha(folder/n) for n in names},actual_pipeline_receipt_sha256=sha(wrapper_path),videos=32,frames=17762,feature_values_independently_recomputed=18756672,scalar_dot_samples=768,maximum_serialization_error=audit['maximum_serialization_error'],source_encoder_usage=p['source_encoder_usage'],new_encoder_forwards=0,new_trainable_heads=0,paid_calls=0,
        scope='Fixed label-free numerical transform preparation,not a new learned model or detector score. All cached projected values/ranks independently checked;tile-list permutation is not verified physical invariance. Raw NPZ derivatives remain local/regenerable;source/outputs are bound by SHA. Concurrent W55 run unchanged.')
    dump(target,proof);print(json.dumps({k:proof[k] for k in ['status','videos','frames','feature_values_independently_recomputed','maximum_serialization_error','completed_detector_benchmark']}),flush=True)


if __name__=='__main__':main()
