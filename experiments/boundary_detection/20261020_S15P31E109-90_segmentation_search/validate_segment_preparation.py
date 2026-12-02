"""Publish numeric preparation with historical failure sources and actual logs."""
from datetime import datetime,timezone
import hashlib
import json
import subprocess
from pathlib import Path
from search import HERE,ROOT,sha,dump
from segment_path_grid import configurations


def read(path):return json.loads(path.read_text(encoding='utf-8'))


def logs(state):
    for step in state['steps']:
        for field in ['stdout','stderr']:assert sha(HERE/step[field])==step[field+'_sha256']


def main():
    whole_dir=HERE/'diagnostics/20261020_segment_templates_v3';ordered_dir=HERE/'diagnostics/20261020_ordered_segments_v1'
    target=ordered_dir/'preparation_publication_validation.json';assert not target.exists()
    whole=read(whole_dir/'receipt.json');ordered=read(ordered_dir/'receipt.json')
    assert whole['status']==ordered['status']=='passed_preparation_only' and not whole['detector_benchmark_run'] and not ordered['detector_benchmark_run']
    for folder,proof in [(whole_dir,whole),(ordered_dir,ordered)]:
        assert all(sha(HERE/n)==h for n,h in proof['source_hashes'].items())
        assert all(sha(folder/n)==h for n,h in proof['outputs'].items())
    assert ordered['parent_preparation_sha256']==sha(whole_dir/'receipt.json') and ordered['inputs']==whole['inputs']
    assert (whole['normalizers'],whole['training_case_banks'],whole['reference_pools'],whole['pilot_interval_tables'],whole['direct_interval_checks'],whole['pilot_paths'])==(32,96,128,16,48,32)
    assert whole['control_arrays_exact']==whole['zero_energy_control_arrays_exact']==whole['zero_energy_control_objectives_exact']==64
    assert (ordered['training_ordered_banks'],ordered['training_ordered_template_instances'],ordered['pilot_interval_tables'],ordered['direct_interval_checks'],ordered['pilot_paths'])==(96,1353,16,48,32)
    assert whole['inputs']['rounding_clipped_template_instances']==15 and whole['inputs']['maximum_annotation_rounding_s']<.001
    cfg=read(HERE/'config_segment_path_search.json');assert len(configurations(cfg))==596
    archive=HERE/'runs'/cfg['score_archive_run'];protocol=read(archive/'protocol.json');folds=protocol['fold_by_video'];items={r['id']:r for r in protocol['inputs']}
    assert len(items)==32 and sum(len(r['segments']) for r in items.values())==451 and sum(len(r['boundaries']) for r in items.values())==419
    assert all(sha(ROOT/r['label'])==r['label_sha256'] for r in items.values())
    groups={v:r['source_group'] for v,r in items.items()}
    for r in read(whole_dir/'reference_pools.json'):
        assert r['references']==sorted(v for v in items if folds[v]!=r['fold'] and groups[v]!=groups[r['video_id']])
    for r in read(whole_dir/'training_banks.json'):
        assert folds[r['video_id']]!=r['fold']
        segments=items[r['video_id']]['segments'];assert r['original_starts']==[s['start_s'] for s in segments] and r['original_ends']==[s['end_s'] for s in segments]
        assert all(abs(d-(s['end_s']-s['start_s']))<=1e-12 for d,s in zip(r['durations'],segments))
    cache=HERE/'feature_sets'/cfg['feature_set'];guard=read(cache/'publication_validation.json');assert guard['status']=='passed'
    assert sha(cache/'publication_validation.json')==whole['inputs']['publication_sha256']
    assert all(sha(cache/n)==h for n,h in whole['inputs']['cache_metadata_hashes'].items())
    assert all(sha(ROOT/r['source'])==r['sha256'] for r in whole['inputs']['records'].values())
    media=[{k:r[k] for k in ['id','video','video_sha256','duration_s']} for r in protocol['inputs']];assert read(cache/'protocol.json')['inputs']==media
    failure_paths=[HERE/'pipeline_receipts'/n for n in ['20261020_segment_template_prep.json','20261020_segment_template2_prep.json']]
    for path in failure_paths:
        state=read(path);assert state['status']=='failed_preserve_partial' and [s['exit_code'] for s in state['steps']]==[0,1];logs(state)
        # Historical failures retain their actual source,not the corrected current file.
        for name,digest in state['source_hashes'].items():
            relative=(HERE/name).relative_to(ROOT).as_posix();blob=subprocess.check_output(['git','show',state['execution_code_commit']+':'+relative],cwd=ROOT)
            assert hashlib.sha256(blob).hexdigest()==digest,(path.name,name)
    first,second=[read(p) for p in failure_paths];assert second['retry_of_sha256']==sha(failure_paths[0])
    third_path=HERE/'pipeline_receipts/20261020_segment_template3_prep.json';third=read(third_path)
    assert third['retry_of_sha256']==sha(failure_paths[1])
    for path in [third_path,HERE/'pipeline_receipts/20261020_ordered_segment_prep.json']:
        state=read(path);assert state['status']=='passed_preparation_only' and all(s['exit_code']==0 for s in state['steps']);logs(state)
        assert all(sha(HERE/n)==h for n,h in state['source_hashes'].items())
    tests=read(HERE/'pipeline_receipts/20261020_segment_path_grid_tests.json');assert tests['status']=='passed' and tests['exit_code']==0 and not tests['detector_benchmark_run']
    for field in ['stdout','stderr']:assert sha(HERE/tests[field])==tests[field+'_sha256']
    assert all(sha(HERE/n)==h for n,h in tests['source_hashes'].items())
    assert 'Ran 12 tests' in (HERE/tests['stderr']).read_text()
    whole_checks=[c for p in read(whole_dir/'pilot_checks.json') for c in p['direct_checks']];ordered_checks=[c for p in read(ordered_dir/'pilot_checks.json') for c in p['checks']]
    assert len(whole_checks)==len(ordered_checks)==48
    maximum=max([c['maximum_error'] for c in whole_checks]+[c['error'] for c in ordered_checks]);assert maximum<=2e-9
    proof=dict(status='passed_preparation_only',completed_utc=datetime.now(timezone.utc).isoformat(),execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),validator_sha256=sha(Path(__file__)),
        whole_receipt_sha256=sha(whole_dir/'receipt.json'),ordered_receipt_sha256=sha(ordered_dir/'receipt.json'),whole_outputs=whole['outputs'],ordered_outputs=ordered['outputs'],maximum_sampled_interval_error=maximum,
        original_labels_unchanged=True,original_template_durations_unchanged=True,preparation_failures_preserved=[dict(path=p.relative_to(HERE).as_posix(),sha256=sha(p)) for p in failure_paths],
        actual_success_receipts={p.relative_to(HERE).as_posix():sha(p) for p in [third_path,HERE/'pipeline_receipts/20261020_ordered_segment_prep.json',HERE/'pipeline_receipts/20261020_segment_path_grid_tests.json']},
        source_feature_extraction_usage=guard['encoder_usage'],new_encoder_forwards=0,new_trainable_heads=0,paid_calls=0,detector_benchmark_run=False,
        scope='Numerical preparation only:32normalizers,96whole/96ordered training banks,128reference pools,64exact original controls,32pilot interval tables/64paths and96direct interval cost samples.12kernel/grid tests. Two failed adapter attempts preserved with original committed sources. No new F1 result or completed detector run.')
    dump(target,proof);print(json.dumps(dict(status=proof['status'],maximum_sampled_interval_error=maximum,failures_preserved=2,detector_benchmark_run=False)),flush=True)


if __name__=='__main__':main()
