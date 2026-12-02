"""Extend the already fixed cached cosine method to the entire frozen dev14."""
import csv
import io
import time
from datetime import datetime, timezone
from pathlib import Path
import numpy as np
from audit_candidate_support import counts
from evaluate_broader_controls import HERE, REPO, FROZEN, read, write, sha


def main():
    parent = HERE/'runs/broader-dev14-controls1'
    protocol = read(parent/'protocol.json')
    out = HERE/'runs/broader-dev14-cosine1'
    out.mkdir(exist_ok=False)
    write(out/'protocol.json', {
        'created_at': datetime.now(timezone.utc).isoformat(), 'task':'S15P31E109-193',
        'parent_protocol_sha256':sha(parent/'protocol.json'),
        'parent_results_sha256':sha(parent/'results.json'), 'code_sha256':sha(Path(__file__)),
        'hypothesis':'Fixed adjacent embedding change may reduce temporal noise relative to historical classifier on the broader exposed cohort. Earlier dev3 negative result preserved, no adoption expected or implied.',
        'method':'Historical cached MobileNet576D, float64 L2 normalization epsilon1e-12, adjacent cosine distance; local maximum >previous >=next; descending score/earlier timestamp ties; >=2s separation, per-video mobile output count CAP, no forced fill.',
        'prior_method_sha256':sha(HERE/'compare_cached_embedding.py'),
        'primary_tolerance_s':3,'secondary_tolerances_s':[1,5],
        'selection':'ALL14 parent inventory, no reference-based selection or fitting.',
        'short_boundary_policy':'Exact reference intersection with endpoints of original annotation segments <=3s; deterministic earliest matching.',
        'time_scope':'Feature load/hash, cached score/selection, reference scoring only; not original encoder/decode or E2E.',
        'new_model_calls':0,'new_decodes':0,'new_fits':0,'usage':None,
    })
    start=time.perf_counter()
    source=read(FROZEN/'results.json')
    frozen={r['id']:r for r in source['mobile']['per_clip']}
    # Import only the exact frozen evaluator functions via the same AST mechanism.
    import ast
    tree=ast.parse((FROZEN/'source/05_ai50_evaluate.py').read_text('utf-8-sig'))
    ns={}
    exec(compile(ast.Module(body=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in ('match_boundaries','counts_metric')],type_ignores=[]),'frozen_evaluator','exec'),ns)
    rows=[];totals={str(t):[0,0,0] for t in (1,3,5)}
    for item in protocol['inventory']:
        file=FROZEN/'features'/(item['id']+'.npz')
        assert sha(file)==item['feature_sha256']
        with np.load(file,allow_pickle=False) as z:
            x=z['embedding'].astype(np.float64);times=z['timestamps_s'].copy()
            mask=z['evaluation_mask'].astype(bool)&z['difference_valid'].astype(bool)
        assert np.isfinite(x).all() and np.all(np.diff(times)>0)
        norm=np.linalg.norm(x,axis=1);assert (norm>1e-12).all()
        y=x/norm[:,None]
        scores=np.r_[0.,1.-np.clip(np.sum(y[1:]*y[:-1],axis=1),-1.,1.)]
        cap=len(frozen[item['id']]['predictions_s']);chosen=[]
        if cap:
            for i in sorted(range(1,len(scores)-1),key=lambda i:(-scores[i],times[i])):
                if mask[i] and scores[i]>scores[i-1] and scores[i]>=scores[i+1] and all(abs(times[i]-times[j])>=2 for j in chosen):
                    chosen.append(i)
                if len(chosen)>=cap:break
        pred=sorted(float(times[i]) for i in chosen);refs=frozen[item['id']]['references_s']
        annotation=REPO/item['annotation_relative_path'];assert sha(annotation)==item['annotation_sha256']
        segments=list(csv.DictReader(io.StringIO(annotation.read_text('utf-8-sig'))))
        short_edges={float(r[k]) for r in segments if float(r['end_s'])-float(r['start_s'])<=3 for k in ('start_s','end_s')}
        short=[r for r in refs if any(abs(r-s)<1e-7 for s in short_edges)]
        metrics={}
        for t in (1,3,5):
            c=counts(pred,refs,t);assigned=ns['match_boundaries'](pred,refs,t);assert len(assigned)==c['tp']
            matched={r for _,r in assigned}
            metrics[str(t)]={**ns['counts_metric'](**c),'short_missed':sum(r not in matched for r in short),'missed_reference_s':[r for r in refs if r not in matched]}
            for j,k in enumerate(('tp','fp','fn')):totals[str(t)][j]+=c[k]
        rows.append({'id':item['id'],'source_sha256':item['video_sha256'],'cache_sha256':sha(file),
                     'cap':cap,'actual_candidates':len(pred),'predictions_s':pred,'short_reference_count':len(short),'metrics':metrics})
    micro={t:ns['counts_metric'](*c) for t,c in totals.items()}
    result={'created_at':datetime.now(timezone.utc).isoformat(),'protocol_sha256':sha(out/'protocol.json'),
            'per_video':rows,'micro':micro,'videos':len(rows),'candidate_cap':sum(r['cap'] for r in rows),
            'actual_candidates':sum(r['actual_candidates'] for r in rows),'short_total':sum(r['short_reference_count'] for r in rows),
            'short_missed_primary':sum(r['metrics']['3']['short_missed'] for r in rows),
            'independent_matching_checks':42,'wall_s':time.perf_counter()-start,'new_model_calls':0,'new_decodes':0,'new_fits':0,'usage':None,
            'adopted':False,'limitation':'Exposed development descriptive evaluation. Historical preprocessing/encoder cost excluded. No semantic-label or new provider evaluation.'}
    write(out/'results.json',result)
    print({k:v for k,v in result.items() if k!='per_video'})


if __name__=='__main__':main()
