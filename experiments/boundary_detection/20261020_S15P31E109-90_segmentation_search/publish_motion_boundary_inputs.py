"""Bind full exact-time motion input audit;not a segmentation benchmark."""
from datetime import datetime,timezone
import itertools
import json
from pathlib import Path
import subprocess
from search import HERE,ROOT,sha,dump


def read(path):return json.loads(path.read_text(encoding='utf-8'))


def main():
    folder=HERE/'diagnostics/20261021_motion_boundary_inputs_v1';target=folder/'preparation_publication_validation.json';assert not target.exists()
    actual_path=HERE/'pipeline_receipts/20261021_motion_boundary_input_prep_v1.json';actual=read(actual_path)
    assert actual['status']=='passed_preparation_only' and len(actual['steps'])==2 and all(s['exit_code']==0 for s in actual['steps'])
    for step in actual['steps']:
        for f in ['stdout','stderr']:assert sha(HERE/step[f])==step[f+'_sha256']
    assert 'Ran 9 tests' in (HERE/actual['steps'][0]['stderr']).read_text(encoding='utf-8')
    assert all(sha(HERE/n)==h for n,h in actual['source_hashes'].items())
    p=read(folder/'protocol.json');r=read(folder/'receipt.json')
    assert r['status']=='passed_preparation_only' and not r['detector_metrics_computed']
    assert p['source_hashes']==r['source_hashes'] and sha(folder/'protocol.json')==r['protocol_sha256']
    assert p['execution_code_commit']==r['execution_code_commit']
    # Git HEAD can advance during a long original process;source hashes bind code.
    assert all(actual['source_hashes'][n]==h==sha(HERE/n) for n,h in p['source_hashes'].items())
    assert all(sha(folder/n)==h for n,h in r['outputs'].items())
    assert (r['outer_training_banks'],r['reference_pools'],r['independent_normalizers'],r['query_descriptor_tables'],r['training_bank_descriptor_tables'],r['independent_distance_panels'])==(96,128,96,2304,1728,288)
    assert r['original_training_events']==1257 and r['maximum_descriptor_error']<=1e-9 and r['maximum_direct_distance_error']<=1e-9
    items={i['id']:i for i in p['inputs']};assert (len(items),len({i['source_group'] for i in items.values()}),sum(len(i['segments']) for i in items.values()),sum(len(i['boundaries']) for i in items.values()))==(32,22,451,419)
    assert all(sha(ROOT/i['label'])==i['label_sha256'] and sha(ROOT/i['video'])==i['video_sha256'] for i in items.values())
    receipt=p['input_receipt'];native=HERE/'feature_sets'/receipt['native_feature_set'];guard=read(native/'publication_validation.json')
    assert guard['status']=='passed_preparation_only' and not guard['completed_detector_benchmark'] and not guard['detector_metrics_computed']
    assert sha(native/'publication_validation.json')==receipt['native_publication_sha256']
    assert all(sha(native/n)==h for n,h in receipt['native_metadata_hashes'].items())
    assert all(sha(HERE/n)==h for n,h in receipt['adapter_source_hashes'].items())
    for row in receipt['native_records'].values():assert sha(ROOT/row['source'])==row['sha256'] and sha(ROOT/row['sample_source'])==row['sample_sha256']
    tables=read(folder/'descriptor_checks.json');keys={(x['fold'],x['video_id'],x['view'],x['half_width_s'],x['role']) for x in tables}
    expected={(f,v,k,w,'query') for f,v,k,w in itertools.product(range(4),items,receipt['views'],receipt['half_widths_s'])}
    expected|={(f,v,k,w,'bank') for f,v,k,w in itertools.product(range(4),items,receipt['views'],receipt['half_widths_s']) if p['fold_by_video'][v]!=f}
    assert len(tables)==len(keys)==len(expected)==4032 and keys==expected
    assert sum(t['rows']*t['dimensions'] for t in tables)==r['descriptor_coordinates_independently_checked']
    assert len(read(folder/'case_banks.json'))==96 and len(read(folder/'reference_pools.json'))==128 and len(read(folder/'distance_checks.json'))==288
    text=['# Exact-time motion boundary inputs:preparation passed','',
        'Same32videos/22source groups,451human segments/419boundaries and original archived candidate positions. Full native motion-feature publication is required,not bypassed. Six temporal forms and0.5/1/2shalf-widths share96raw normalizers. No label merge,boundary movement or count quota.','',
        'All96training banks/128reference pools independently rebuilt;1257original training-event instances across folds remain distinct canonical events. Augmented feature alternatives:'+str(r['augmented_samples'])+';out-of-support alternatives dropped:'+str(r['dropped_augmented_centers'])+';proposal fallback banks:'+str(r['proposal_uniform_fallback_banks'])+'. Query outer fold/source group excluded,including training-selection queries.','',
        'All2304candidate+1728training-bank descriptor tables independently integrated at exact arbitrary times from sparse overlaps and independent normalizers:'+str(r['descriptor_coordinates_independently_checked'])+'coordinates,maxerror'+format(r['maximum_descriptor_error'],'.12g')+'.288sampled distance panels compare exact events,min-over-jitter canonical events and two backgrounds to direct SciPy distances/nearest3;maxerror'+format(r['maximum_direct_distance_error'],'.12g')+'. Nine actual math tests passed. These panels are not all future score curves.','',
        'No detector settings,predictions,F1,IoU,new model/head/encoder or paid API. Native flow is estimated image motion,not verified hand/object dynamics or exact decoderPTS. Training-label reuse/development exposure remain limitations. Subsequent detector grid/control/score/matching/scene review require separate evidence. Primary1sF185%remains unmet;prior observed53.6408%F1and separate-policy60.3761%IoUare unchanged.','']
    readme=folder/'README.md';assert not readme.exists();readme.write_bytes(('\n'.join(text)).encode())
    names=['protocol.json','case_banks.json','reference_pools.json','descriptor_checks.json','distance_checks.json','receipt.json','README.md']
    proof=dict(status='passed_preparation_only',detector_metrics_computed=False,completed_utc=datetime.now(timezone.utc).isoformat(),
        execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),publisher_sha256=sha(Path(__file__)),
        hashes={n:sha(folder/n) for n in names},actual_pipeline_receipt_sha256=sha(actual_path),native_publication_sha256=sha(native/'publication_validation.json'),
        input_receipt=receipt,outer_training_banks=96,reference_pools=128,query_descriptor_tables=2304,training_bank_descriptor_tables=1728,
        descriptor_coordinates_independently_checked=r['descriptor_coordinates_independently_checked'],independent_distance_panels=288,paid_calls=0,
        scope='Published exact-time motion descriptor/bank preparation only;no detector performance or independent generalization result.')
    dump(target,proof);print(json.dumps({k:v for k,v in proof.items() if k not in ['hashes','input_receipt','scope']}),flush=True)


if __name__=='__main__':main()
