"""Publish verified classical motion features only;no detector result is implied."""
from datetime import datetime,timezone
import json
from pathlib import Path
import subprocess
from search import HERE,ROOT,sha,dump


def read(path):return json.loads(path.read_text(encoding='utf-8'))


def checked_job(path,status):
    r=read(path);assert r['status']==status and r['exit_code']==0
    assert all(sha(HERE/n)==h for n,h in r['source_hashes'].items())
    for f in ['stdout','stderr']:assert sha(HERE/r[f])==r[f+'_sha256']
    return r


def main():
    folder=HERE/'feature_sets/20261021_classical_motion_boundaries_v1';target=folder/'publication_validation.json';assert not target.exists()
    native_path=HERE/'pipeline_receipts/20261021_motion_boundary_native_v1.json';native=checked_job(native_path,'native_features_complete_independent_replay_pending')
    replay_path=HERE/'pipeline_receipts/20261021_motion_boundary_replay_v1.json';replay=checked_job(replay_path,'passed_preparation_only')
    kernel_path=HERE/'pipeline_receipts/20261021_motion_boundary_kernel_v1.json';kernel=checked_job(kernel_path,'passed_preparation_only')
    assert 'Ran 6 tests' in (HERE/kernel['stderr']).read_text(encoding='utf-8')
    p=read(folder/'protocol.json');v=read(folder/'validation.json');r=read(folder/'receipts.json');ind=read(folder/'independent_validation.json')
    assert v['status']=='passed_native_preparation_independent_sample_replay_pending' and ind['status']=='passed_preparation_only'
    assert len(r)==v['videos']==ind['videos']==32 and sum(x['samples'] for x in r.values())==v['native_frames']==ind['native_frames']==35524
    assert sum(x['descriptor_coordinates_checked'] for x in r.values())==v['descriptor_coordinates_independently_checked']==ind['all_native_values_independently_compared_during_extraction']==14209600
    assert ind['all_native_values_finite_nonnegative_checked']==14209600 and ind['sampled_descriptor_coordinates_recomputed']==38400
    assert ind['sampled_original_gray_pairs_exact']==ind['sampled_flow_arrays_exact']==ind['sampled_descriptors_recomputed']==96
    assert v['maximum_float64_independent_error']<=1e-9 and v['maximum_float32_serialization_error']<=1e-4
    assert ind['maximum_sampled_float64_error']<=1e-9 and ind['maximum_sampled_serialization_error']<=1e-4
    assert p['label_inputs']==p['paid_calls']==p['new_encoder_forwards']==p['new_trainable_heads']==0
    assert not p['detector_metrics_computed'] and not ind['detector_metrics_computed']
    assert native['kernel_receipt_sha256']==sha(kernel_path)==p['kernel_test_receipt_sha256']
    assert replay['native_pipeline_receipt_sha256']==sha(native_path)
    assert replay['independent_validation_sha256']==sha(folder/'independent_validation.json')
    for proof in [p,v,ind]:assert all(sha(HERE/n)==h for n,h in proof['source_hashes'].items())
    assert all(sha(folder/n)==h for n,h in ind['input_hashes'].items())
    assert all(sha(folder/n)==h for n,h in ind['outputs'].items())
    sample_checks=read(folder/'sample_replay_checks.json');cache_checks=read(folder/'native_cache_checks.json');assert len(sample_checks)==96 and len(cache_checks)==32
    assert len({(x['video_id'],x['frame_index']) for x in sample_checks})==96
    assert all(x['original_gray_arrays_exact'] and x['flow_array_exact'] and x['serialized_descriptor_exact'] for x in sample_checks)
    media={i['id']:i for i in p['inputs']};assert set(media)==set(r)=={x['video_id'] for x in cache_checks}
    cache_manifest={};logs=[]
    for vid,item in media.items():
        record=r[vid];assert set(item)=={'id','video','video_sha256','duration_s'}
        assert sha(ROOT/item['video'])==item['video_sha256']==record['video_sha256']
        assert sha(ROOT/record['source'])==record['sha256'] and sha(ROOT/record['sample_source'])==record['sample_sha256']
        assert sha(HERE/record['decoder_stderr'])==record['decoder_stderr_sha256'];logs.append((HERE/record['decoder_stderr']).relative_to(folder).as_posix())
        cache_manifest[vid]={k:record[k] for k in ['source','sha256','sample_source','sample_sha256','samples','frame_size']}
    for record in cache_checks:
        assert sha(HERE/record['decoder_stderr'])==record['decoder_stderr_sha256'];logs.append((HERE/record['decoder_stderr']).relative_to(folder).as_posix())
    assert len(logs)==len(set(logs))==64
    parent=p['media_manifest_source'];assert sha(HERE/parent['source'])==parent['sha256'] and sha((HERE/parent['source']).parent/'publication_validation.json')==parent['publication_sha256']
    readme=folder/'README.md';assert not readme.exists()
    text=['# Verified classical motion-boundary features;no detector benchmark','',
        'Same32original videos,35524native4fps frames. New area-resized width256is explicit versus historical160. Classical Farneback flow,median translation removal,4x4cells,cyclic8-bin HOF plus active fraction and MBHx/MBHy. Native shapeN x16x25;derived HOF/MBH/joint dimensions144/256/400. No human labels/counts enter extraction;new model/encoder/head and paid API0.','',
        'Six committed math tests passed. All14209600descriptor coordinates were independently integrated during actual extraction;maximum float64 error'+format(v['maximum_float64_independent_error'],'.12g')+',maximum float32serialization error'+format(v['maximum_float32_serialization_error'],'.12g')+'. Separate-process replay checks all native values/timestamps/layouts and96fixed label-blind original-video gray pairs,flow arrays and serialized descriptors. All96arrays match exactly;independent sample float64 error'+format(ind['maximum_sampled_float64_error'],'.12g')+'.','',
        'NPZ feature/sample caches are local and regenerable. Code,protocol,receipts,actual logs,independent checks and this publication guard are shared in Git. Deterministic flow is estimated motion,not verified hand/object dynamics. Nominal index/4targets are not exact decoderPTS. No F1,recall,IoU or robot-control latency is established by feature preparation.','',
        'A later detector needs a separately frozen temporal adapter/grid,outer-fold/source-group exclusion,unchanged human density,independent matching and actual scene review. Primary1sF185%remains unmet;prior observed53.6408%F1and separate-policy60.3761%IoUare unchanged.','']
    readme.write_bytes(('\n'.join(text)).encode())
    names=['protocol.json','receipts.json','validation.json','independent_validation.json','native_cache_checks.json','sample_replay_checks.json','README.md']+sorted(logs)
    proof=dict(status='passed_preparation_only',completed_utc=datetime.now(timezone.utc).isoformat(),execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        publisher_sha256=sha(Path(__file__)),hashes={n:sha(folder/n) for n in names},local_cache_manifest=cache_manifest,
        native_pipeline_receipt_sha256=sha(native_path),independent_replay_receipt_sha256=sha(replay_path),kernel_receipt_sha256=sha(kernel_path),
        videos=32,native_frames=35524,descriptor_coordinates_independently_compared_during_extraction=14209600,sampled_original_gray_pairs_exact=96,sampled_flow_arrays_exact=96,
        dimensions=p['dimensions'],label_inputs=0,new_encoder_inference=0,new_trainable_heads=0,paid_calls=0,completed_detector_benchmark=False,detector_metrics_computed=False,
        scope='Label-free classical-feature preparation only. All native math compared during extraction;separate original-video replay covers3fixed nominal indices/video. No detector accuracy,measured dynamics or exactPTS claim.')
    dump(target,proof);print(json.dumps({k:v for k,v in proof.items() if k not in ['hashes','local_cache_manifest','scope']}),flush=True)


if __name__=='__main__':main()
