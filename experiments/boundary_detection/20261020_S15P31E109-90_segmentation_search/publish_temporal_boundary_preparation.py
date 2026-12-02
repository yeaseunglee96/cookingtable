"""Bind completed bank/anchor preparation evidence and actual successful logs."""
from datetime import datetime,timezone
import json
import subprocess
from search import HERE,ROOT,sha,dump


def main():
    out=HERE/'diagnostics/20261021_temporal_boundary_inputs_v1';target=out/'preparation_publication_validation.json';assert not target.exists()
    path=HERE/'pipeline_receipts/20261021_temporal_boundary_prep.json';actual=json.loads(path.read_text())
    assert actual['status']=='passed_preparation_only' and len(actual['steps'])==2 and all(s['exit_code']==0 for s in actual['steps'])
    for step in actual['steps']:
        for field in ['stdout','stderr']:assert sha(HERE/step[field])==step[field+'_sha256']
    assert 'Ran 6 tests' in (HERE/actual['steps'][0]['stderr']).read_text()
    assert all(sha(HERE/n)==h for n,h in actual['source_hashes'].items())
    p=json.loads((out/'protocol.json').read_text());r=json.loads((out/'receipt.json').read_text())
    assert r['status']=='passed_preparation_only' and not r['detector_metrics_computed']
    assert sha(out/'protocol.json')==r['protocol_sha256'] and p['source_hashes']==r['source_hashes']
    assert p['execution_code_commit']==actual['execution_code_commit']==r['execution_code_commit']
    assert all(sha(HERE/n)==h for n,h in r['source_hashes'].items()) and all(sha(out/n)==h for n,h in r['outputs'].items())
    assert (r['outer_training_banks'],r['reference_pools'],r['independent_normalizers'],r['query_descriptor_tables'],r['training_bank_descriptor_tables'],r['independent_distance_panels'])==(96,128,96,1152,864,144)
    assert r['original_training_events']==1257 and r['maximum_descriptor_error']<=2e-10 and r['maximum_direct_distance_error']<=2e-10
    assert all(sha(ROOT/i['label'])==i['label_sha256'] for i in p['inputs'])
    receipt=p['input_receipt'];temporal=HERE/'feature_sets'/receipt['temporal_feature_set'];parent=HERE/'feature_sets'/receipt['parent_feature_set']
    assert sha(temporal/'publication_validation.json')==receipt['temporal_publication_sha256']
    assert all(sha(temporal/n)==h for n,h in receipt['temporal_metadata_hashes'].items())
    assert sha(parent/'publication_validation.json')==receipt['parent_publication_sha256'] and all(sha(parent/n)==h for n,h in receipt['parent_metadata_hashes'].items())
    assert all(sha(ROOT/v['source'])==v['sha256'] for v in receipt['parent_records'].values())
    text=f'''# Exact-time temporal boundary inputs: preparation passed

All96outer-training banks and128source-group/fold-excluded reference pools were
independently rebuilt. Original1257training-event instances remain distinct events;
fixed jitter samples are alternative features,not new event votes or GT labels.
Out-of-support jitter samples dropped:{r['dropped_augmented_centers']}. Proposal
background fallback banks:{r['proposal_uniform_fallback_banks']}. Empty local
background banks are not silently relabeled;the audited pooled panels have backgrounds.

All1152candidate and864training-bank descriptor tables were independently rebuilt
at exact arbitrary timestamps from sparse cell overlaps/separate normalization:
{r['descriptor_coordinates_independently_checked']}coordinates,max absolute error
{r['maximum_descriptor_error']:.17g}.144distance panels compared exact-event,
min-over-jitter-event and two negative pools against SciPy direct distances/nearest3;
maximum error{r['maximum_direct_distance_error']:.17g}. Six mathematical tests passed.
These distance panels use fixed sampled query anchors,not all future score curves.

No detector grid/predictions,F1,new encoder/head or paid API calls. Same32videos,
22groups,451segments/419boundaries and archived anchors;human density unchanged.
The56completed detector runs and observed conditional F153.6408%remain unchanged;
primary1s85%research is unfinished. Offline4slookahead/training-reference label reuse
and repeated development exposure remain explicit. See
[fixed protocol](../../TEMPORAL_BOUNDARY_PROTOCOL.md) and [actual audit](receipt.json).
'''
    (out/'README.md').write_text(text,encoding='utf-8')
    names=['protocol.json','receipt.json','case_banks.json','reference_pools.json','descriptor_checks.json','distance_checks.json','README.md']
    dump(target,dict(status='passed_preparation_only',detector_metrics_computed=False,
        created_utc=datetime.now(timezone.utc).isoformat(),execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        finalizer_sha256=sha(HERE/'publish_temporal_boundary_preparation.py'),hashes={n:sha(out/n) for n in names},
        actual_pipeline_receipt_sha256=sha(path),input_receipt=receipt,paid_calls=0,new_encoder_forwards=0,new_trainable_heads=0,
        scope='Exact-time input and sampled distance preparation only;no detector performance/generalization claim.'))
    print('passed_preparation_only',flush=True)


if __name__=='__main__':main()
