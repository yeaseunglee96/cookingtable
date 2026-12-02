"""Predeclared final decoder includes adjacent transitions, without forcing cut counts."""
import argparse,itertools,pathlib,json
import numpy as np
import torch
from scipy.ndimage import gaussian_filter1d
from cache_scores import HERE,OLD,core,fixed
from stage import StageNet,predict

OUT=HERE/'runs/stage_decode_v2'
def decode(i,z,c):
    y=(1-c['pair_fusion'])*z['score__'+i['id']]+c['pair_fusion']*z['pair__'+i['id']]
    if c['sigma']:y=gaussian_filter1d(y,c['sigma'])
    active=np.arange(1,len(y)-1);active=active[y[active]>=c['threshold']]
    if c['mode']=='peaks':active=active[(y[active]>=y[active-1])&(y[active]>y[active+1])]
    elif c['mode']=='episode_edges':
        groups=np.split(active,np.flatnonzero(np.diff(active)>1)+1);active=np.unique([j for g in groups if len(g) for j in [g[0],g[-1]]]).astype(int)
    chosen=[]
    for j in sorted(active,key=lambda j:(-float(y[j]),int(j))):
        t=float(i['times'][j])
        if 0<t<i['duration_s'] and all(abs(t-v)>=c['spacing'] for v in chosen):chosen.append(t)
    return np.sort(chosen)

def evaluate(items,z,c,tol=1):
    total=np.zeros(3,dtype=int);rows=[]
    for i in items:
        pred=decode(i,z,c);m=core.counts(pred,i['bounds'],tol);total+=m;rows.append(dict(video_id=i['id'],times=pred.tolist(),**core.metric(*m)))
    return core.metric(*map(int,total)),rows

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--freeze',action='store_true');args=parser.parse_args()
    if args.freeze:
        OUT.mkdir(parents=True,exist_ok=False)
        grid=[dict(threshold=t,sigma=s,spacing=d,pair_fusion=a,mode=m) for t,s,d,a,m in itertools.product([.05,.1,.15,.2,.3,.4,.5,.6,.7,.8,.9],[0,.5],[1,2,3],[0,.25,.5],['peaks','all','episode_edges'])]
        core.dump(OUT/'protocol.json',dict(at=core.now(),grid=grid,source_sha256=core.sha(__file__),model_source_sha256=core.sha(HERE/'stage.py'),
            status='final_decoder_protocol_frozen_before_stage_v1_results_available',stage_results_exist=(HERE/'runs/stage_v1/results.json').exists(),
            reason='Three observed adjacent-reference competitions require allowing adjacent above-threshold samples as well as peaks.',
            selection='stage variants only FP<46 max TP then min FP then stable id; matched boundary-only ablation separately',
            no_fixed_count=True,test_exposed=True,test_selection=False,final_candidate='Use this selection independent of stage_v1 test result.'))
        (OUT/'source_snapshot.py').write_bytes(pathlib.Path(__file__).read_bytes());print('FROZEN',flush=True);return
    p=core.read(OUT/'protocol.json');assert core.sha(__file__)==p['source_sha256'];assert not p['stage_results_exist']
    modelout=HERE/'runs/stage_v1';mp=core.read(modelout/'protocol.json');assert core.sha(HERE/'stage.py')==p['model_source_sha256']
    training,split,receipts,audit=fixed.inputs(core.read(OLD/'config.yaml'));allitems=[i for v in split.values() for i in v];curves=np.load(modelout/'validation_scores.npz');rows=[]
    for spec in mp['specs']:
        z={k:curves[spec['name']+'__'+k] for i in split['validation'] for k in ['score__'+i['id'],'pair__'+i['id']]}
        for c in p['grid']:
            if spec['name']=='boundary_only' and c['pair_fusion']!=0:continue
            met,_=evaluate(split['validation'],z,c);rows.append(dict(id=len(rows),spec=spec['name'],config=c,**met))
    core.dump(OUT/'validation_grid.json',rows);choose=lambda rr:min([r for r in rr if r['fp']<46],key=lambda r:(-r['tp'],r['fp'],r['id']))
    selected=choose([r for r in rows if r['spec']!='boundary_only']);ablation=choose([r for r in rows if r['spec']=='boundary_only'])
    core.dump(OUT/'selection_freeze.json',dict(at=core.now(),selected=selected,ablation=ablation,protocol_sha256=core.sha(OUT/'protocol.json'),validation_grid_sha256=core.sha(OUT/'validation_grid.json'),test_forward_count=0))
    torch.set_num_threads(4);torch.backends.cudnn.benchmark=False;torch.backends.cudnn.deterministic=True;torch.backends.cuda.matmul.allow_tf32=False;torch.backends.cudnn.allow_tf32=False
    results={};exports={}
    for method,sel in [('stage',selected),('ablation',ablation)]:
        scores=[];checkpoints=[]
        for seed in mp['seeds']:
            folder=modelout/sel['spec']/f'seed{seed}';ck=torch.load(folder/'best.pt',map_location='cpu',weights_only=False);model=StageNet(len(ck['mean'])).cuda();model.load_state_dict(ck['state_dict']);scores.append(predict(model,allitems,ck['mean'],ck['std']))
            checkpoints.append(dict(seed=seed,path=(folder/'best.pt').relative_to(HERE).as_posix(),sha256=core.sha(folder/'best.pt')))
        z={k:np.mean([s[k] for s in scores],axis=0) for k in scores[0]};np.savez_compressed(OUT/f'{method}_scores.npz',**z,**{f'seed{s}__'+k:a for s,ss in zip(mp['seeds'],scores) for k,a in ss.items()});results[method]={}
        for name,items in split.items():
            results[method][name]={}
            for tol in [1,3,5]:
                met,pred=evaluate(items,z,sel['config'],tol);results[method][name][str(tol)]=met
                if tol==1:core.dump(OUT/f'{method}_{name}_predictions.json',pred)
        exports[method]=dict(checkpoints=checkpoints,decoder=sel['config'])
    core.dump(OUT/'model_bundle.json',dict(at=core.now(),default=exports['stage'],ablation=exports['ablation'],no_fixed_count=True,features='L2 normalized 768-d Gemma plus abs frame difference; 1fps; train-only mean/std',model_source_sha256=core.sha(HERE/'stage.py'),decoder_sha256=core.sha(__file__)))
    core.dump(OUT/'results.json',results);print(json.dumps(dict(selected=selected,ablation=ablation,results=results)),flush=True)

if __name__=='__main__':main()
