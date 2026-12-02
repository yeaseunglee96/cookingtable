"""Global penalized linear-kernel segmentation; no learned boundary classifier."""
import importlib.util
import argparse
import itertools
from pathlib import Path
import shutil
import time
import numpy as np
import torch

H = Path(__file__).resolve().parent
s = importlib.util.spec_from_file_location('global_parent', H / 'pair.py')
m = importlib.util.module_from_spec(s);s.loader.exec_module(m)
p = m.p


def optimal_segments(x, penalty, min_length):
    """Exact DP: sum within-segment squared errors + penalty per internal cut.

    O(N^2*d) time, O(N*d) memory. Earliest start wins an exact tie.
    All indexes are sample indexes, not seconds; preprocessing guarantees 1fps.
    """
    n = len(x)
    if n < min_length:
        return [], float(np.sum((x - x.mean(0)) ** 2)) if n else 0.
    pref = np.vstack([np.zeros((1, x.shape[1])), np.cumsum(x, axis=0)])
    sq = np.r_[0., np.cumsum(np.sum(x*x, axis=1))]
    cost = np.full(n+1, np.inf);cost[0] = -penalty
    previous = np.full(n+1, -1, dtype=int)
    for end in range(min_length, n+1):
        if end % 128 == 0 and (H/'STOP').exists():
            raise InterruptedError('User stop at DP row boundary; no DP resume checkpoint')
        starts = np.arange(end-min_length+1)
        meansum = pref[end] - pref[starts]
        sse = np.maximum(0., sq[end]-sq[starts]-np.sum(meansum*meansum, axis=1)/(end-starts))
        values = cost[starts] + sse + penalty
        pick = int(np.argmin(values));cost[end] = values[pick];previous[end] = starts[pick]
    cuts = [];end = n
    while previous[end] > 0:
        end = previous[end];cuts.append(int(end))
    return sorted(cuts), float(cost[n])


def evaluate(items, predictions):
    # Global DP already yields a set of cuts, including adjacent cuts. Local peak
    # extraction would silently drop plateau-adjacent boundaries; bypass it here.
    original = p.ev.peaks
    p.ev.peaks = lambda times, scores, valid, threshold, nms_s: [float(times[k]) for k in range(1,len(times)-1) if valid[k] and scores[k]>=threshold]
    try:
        scores = {}
        for i in items:
            v = np.full(len(i['times']), -1., np.float32)
            v[predictions[i['id']]] = 1.
            scores[i['id']] = v
        return p.metric(items, scores, .5, 0.)
    finally:
        p.ev.peaks = original


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',required=True)
    ap.add_argument('--grid',choices=['coarse','fine'],default='coarse');args=ap.parse_args()
    out = H / 'runs'/args.run;out.mkdir(exist_ok=False)
    torch.set_num_threads(4)
    train,tune,dev,inputs,groups = p.load_data()
    roots = [H/'global_segments.py',H/'pair.py',m.MOBILE/'run.py',m.MOBILE.with_name('20261026_S15P31E109-193_context_confirm')/'run.py',p.H/'run.py',p.OLD/'ai50_model.py',p.OLD/'ai50_evaluate.py']
    for f in roots:
        dest = out/'source'/f'{roots.index(f):02d}_{f.name}';dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(f,dest)
    embeddings = {}
    for i in train+tune+dev:
        e = p.am.load_features(p.DATA,i['meta'])['embedding'].astype(np.float64)
        embeddings[i['id']] = e/np.maximum(np.linalg.norm(e,axis=1,keepdims=True),1e-8)
    fit = []
    for i in train:
        indexes = np.flatnonzero(i['mask'])
        if len(indexes):
            idx = indexes[np.linspace(0,len(indexes)-1,min(256,len(indexes)),dtype=int)]
            fit.append(embeddings[i['id']][idx])
    x = np.concatenate(fit);mean = x.mean(0)
    covariance = torch.from_numpy((x-mean).T@(x-mean)/len(x))
    eigenvalues,eigenvectors = torch.linalg.eigh(covariance)
    projection = eigenvectors[:,-16:].numpy()
    scale = max(float(eigenvalues[-16:].sum()),1e-8)**.5
    np.savez_compressed(out/'train_pca.npz',mean=mean,projection=projection,scale=scale)
    projected = {key:((e-mean)@projection/scale) for key,e in embeddings.items()}
    protocol = {'at':p.now(),'jira':'S15P31E109-193','hypothesis':'Global segment consistency may suppress repeated-motion false positives without more encoder/LLM compute',
                'objective':'sum within-segment SSE + lambda * internal cuts; exact DP; independent feature-valid blocks',
                'grid':{'penalty':([.1,.3,1.,3.,10.] if args.grid=='coarse' else [.005,.01,.02,.04,.07]),'min_length_samples':[1,2]},
                'grid_rationale':('initial predeclared grid' if args.grid=='coarse' else 'coarse tune8 best hit lowest penalty edge; lower penalties predeclared before reading coarse development metrics'),
                'selection':'same P>=.60/R>=.40 feasibility then F1 then precision on tune8 only',
                'pca':{'dimension':16,'fit_originals':sorted({i['original'] for i in train}),'fit_frames':len(x),
                       'sampling':'max256 evenly spaced valid samples per TRAIN22 clip','whiten':False,'scale':'sqrt train projected total variance'},
                'inputs':inputs,'encoder':p.read(p.DATA/'features/extractor.json'),
                'source_sha256':{str(f.relative_to(p.R)):p.sha(f) for f in roots},'pca_sha256':p.sha(out/'train_pca.npz'),
                'reference_labels_used_for_pca':False,'test4_evaluated':False,'final_evaluated':False,
                'exposure':'tune8 and development16 previously exposed','new_encoder_forwards':0,'direct_api_calls':0,'runpod_calls':0,
                'inspiration':'https://thoth.inrialpes.fr/people/potapov/med_summaries.html; own linear SSE DP, not KTS paper reproduction',
                'boundary_policy':'cut at first sample of right segment; no local peak/NMS; exclude clip edges; no artificial cuts at validity-block edges',
                'gap_policy':'split valid blocks at missing index or timestamp delta >1.5s',
                'safety_policy':'cancel check every128 DP rows, max6000 samples per block; no DP resume checkpoint'}
    p.dump(out/'protocol.json',protocol)
    def predict(items,penalty,minimum):
        result={};elapsed=[]
        for i in items:
            begin=time.perf_counter();mask=np.asarray(i['mask'],bool);n=len(mask);cuts=[]
            valid=np.flatnonzero(mask)
            blocks=np.split(valid,np.where((np.diff(valid)>1)|(np.diff(i['times'][valid])>1.5))[0]+1)
            for block in blocks:
                if not len(block):continue
                if len(block)>6000:raise RuntimeError('DP_SAMPLE_SAFETY_LIMIT_EXCEEDED')
                local,_=optimal_segments(projected[i['id']][block],penalty,minimum)
                cuts.extend(int(block[k]) for k in local)
            result[i['id']]=cuts;elapsed.append(time.perf_counter()-begin)
        return result,{'dp_only_s':sum(elapsed),'dp_only_rtf':sum(elapsed)/sum(i['duration'] for i in items),
                       'scope':'warm projected cache; excludes PCA projection, encoder, decode, file IO'}
    rows=[]
    for penalty,minimum in itertools.product(protocol['grid']['penalty'],protocol['grid']['min_length_samples']):
        if (H/'STOP').exists():raise InterruptedError('User stop')
        predictions,speed=predict(tune,penalty,minimum)
        metrics=evaluate(tune,predictions)
        row={'id':f'g{len(rows)+1:03d}','penalty':penalty,'min_length_samples':minimum,'selection':metrics,'speed':speed}
        rows.append(row);p.dump(out/'results.json',{'rows':rows})
        print(row['id'],metrics['micro']['3'],speed,flush=True)
    def rank(row):
        v=row['selection']['micro']['3'];return(v['precision']>=.6 and v['recall']>=.4,v['f1'],v['precision'])
    best=max(rows,key=rank)
    p.dump(out/'selection_freeze.json',{'at':p.now(),'best':best['id'],'scope':'tune8 only','promotion_allowed':False})
    predictions,speed=predict(dev,best['penalty'],best['min_length_samples'])
    p.dump(out/'raw_development_cuts.json',{i['id']:{'sample_indices':predictions[i['id']],
           'timestamps_s':[float(i['times'][k]) for k in predictions[i['id']]],
           'metric_eligible_indices':[k for k in predictions[i['id']] if 0<k<len(i['times'])-1]} for i in dev})
    p.dump(out/'exposed_development.json',{'candidate':evaluate(dev,predictions),'speed':speed,'exposure':'previously_exposed_development_not_independent_test'})
    p.dump(out/'round_completion.json',{'at':p.now(),'research_state':'active','round_status':'COMPLETE','best':best['id'],'trials':len(rows),'promotion_allowed':False,'test4_evaluated':False})


if __name__=='__main__':main()
