"""First-media-ID motion profile/contrast pilot;no GT or detector metrics."""
from datetime import datetime,timezone
import hashlib
import json
import subprocess
import numpy as np
from threadpoolctl import threadpool_limits
from search import HERE,ROOT,sha,dump
from motion_temporal_features import load_moments,descriptor,VIEWS,WINDOWS,view_spec
from verify_temporal_bin_cache import overlap_weights


def array_hash(x):return hashlib.sha256(np.asarray(x,dtype='<f8').tobytes()).hexdigest()


def main():
    out=HERE/'diagnostics/20261021_motion_temporal_pilot_v1';out.mkdir(exist_ok=False)
    parent=HERE/'feature_sets/20261021_classical_motion_boundaries_v1';native=json.loads((parent/'protocol.json').read_text())
    replay_folder=HERE/'diagnostics/20261021_motion_replay_pilot_v1';replay=json.loads((replay_folder/'receipt.json').read_text())
    assert replay['status']=='passed_verifier_preparation_only' and replay['native_protocol_sha256']==sha(parent/'protocol.json')
    assert all(sha(replay_folder/n)==h for n,h in replay['outputs'].items())
    vid=min(i['id'] for i in native['inputs']);assert replay['video_id']==vid
    media=next(i for i in native['inputs'] if i['id']==vid);record=json.loads((replay_folder/'completed_native_record_snapshot.json').read_text())
    path=ROOT/record['source'];assert sha(path)==record['sha256']==replay['native_cache_sha256']
    names=['probe_motion_temporal.py','motion_temporal_features.py','test_motion_temporal_features.py','MOTION_TEMPORAL_ADAPTER_PROTOCOL.md',
        'motion_boundary_features.py','segment_template_energy.py','temporal_bin_features.py','verify_temporal_bin_cache.py']
    for name in names:
        relative=(HERE/name).relative_to(ROOT).as_posix();assert subprocess.check_output(['git','rev-parse','HEAD:'+relative],cwd=ROOT).strip()==subprocess.check_output(['git','hash-object',relative],cwd=ROOT).strip(),'Commit source before actual pilot'
    moments=load_moments(path,media['duration_s'])
    with np.load(path) as a:times=a['times'].copy();motion=a['motion'].astype(float)
    n=len(times);duration=media['duration_s'];edges=np.r_[times,duration];weights=np.diff(edges)
    raw=dict(hof=motion[:,:,:9].reshape(n,144),mbh=motion[:,:,9:].reshape(n,256),joint=motion.reshape(n,400))
    offgrid=np.asarray([.125,.375,duration*.371,duration-.125,duration]);centers=np.r_[times,offgrid]
    assert n==record['samples']==864 and len(offgrid)==5 and np.all((centers>=0)&(centers<=duration))
    normalizers={};results=[];worst=0.;coordinates=0
    with threadpool_limits(limits=1):
        operators={w:overlap_weights(edges,centers,w) for w in WINDOWS}
        for kind,x in raw.items():
            mu=np.average(x,axis=0,weights=weights);variance=float(np.average(np.sum((x-mu)**2,axis=1),weights=weights));scale=float(np.sqrt(variance)) if variance>1e-12 else 1.
            m=moments[kind];np.testing.assert_allclose(m.center,mu,atol=1e-10,rtol=0);np.testing.assert_allclose([m.variance,m.scale],[variance,scale],atol=1e-9,rtol=1e-12)
            normalized=(x-mu)/scale;normalizers[kind]=dict(center=mu.tolist(),variance=variance,scale=scale)
            for window,operator in operators.items():
                means=(operator@normalized).reshape(len(centers),3,x.shape[1])
                for mode in ['contrast','profile']:
                    expected=(means-means.mean(axis=1,keepdims=True))/np.sqrt(3) if mode=='contrast' else means/np.sqrt(3)
                    expected=expected.reshape(len(centers),-1);actual=descriptor(m,centers,window,mode)
                    error=float(np.max(abs(actual-expected)));np.testing.assert_allclose(actual,expected,atol=1e-9,rtol=0);worst=max(worst,error);coordinates+=actual.size
                    results.append(dict(view=kind+'_'+mode,half_width_s=window,shape=list(actual.shape),coordinates=actual.size,
                        maximum_independent_error=error,production_array_sha256=array_hash(actual),independent_array_sha256=array_hash(expected),edge_extended_centers=int(np.count_nonzero((centers-window<0)|(centers+window>duration)))))
    assert len(results)==18 and {r['view'] for r in results}==set(VIEWS)
    assert coordinates==12513600 and sum(m.shape[0] for m in operators.values())==7821
    assert sha(path)==record['sha256']
    dump(out/'descriptor_checks.json',results);dump(out/'normalizers.json',normalizers)
    proof=dict(status='passed_math_preparation_only',created_utc=datetime.now(timezone.utc).isoformat(),execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        source_hashes={n:sha(HERE/n) for n in names},native_protocol_sha256=sha(parent/'protocol.json'),native_cache_sha256=record['sha256'],native_replay_pilot_sha256=sha(replay_folder/'receipt.json'),
        video_id=vid,native_frames=n,centers=len(centers),offgrid_centers=offgrid.tolist(),views=VIEWS,half_widths_s=WINDOWS,
        normalizers_independently_rebuilt=3,full_arrays_compared=18,coordinates_independently_compared=coordinates,overlap_weight_rows=7821,maximum_float64_error=worst,
        outputs={name:sha(out/name) for name in ['descriptor_checks.json','normalizers.json']},detector_metrics_computed=False,paid_calls=0,
        scope='One label-blind completed native cache;all native centers plus5offgrid centers,6forms x3windows. Independent normalizers and sparse overlap integrate every descriptor coordinate. No query GT/candidates,full32-video adapter or detector result.')
    dump(out/'receipt.json',proof);print(json.dumps({k:v for k,v in proof.items() if k not in ['source_hashes','outputs','scope']}),flush=True)


if __name__=='__main__':main()
