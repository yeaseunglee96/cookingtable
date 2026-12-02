"""Frozen single-source development diagnostic, not a label-accuracy claim."""
import ast
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import time

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
WS = HERE.parents[3]
OLD = HERE.with_name('20261027_S15P31E109-193_agy_context_1fps') / 'runs/agy-1fps-001'
HUMAN = WS / 'S15P31E109/experiments/boundary_detection/20261026_S15P31E109-193_human_dev/runs/frozen_v3'


def read(p):
    return json.loads(p.read_text(encoding='utf-8-sig'))


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def dump(p, d):
    with p.open('x', encoding='utf-8') as f:
        json.dump(d, f, ensure_ascii=False, indent=2)
        f.write('\n')


def main():
    out = HERE / 'runs/dev107-fixed-v1'
    out.mkdir(exist_ok=False)
    # Freeze source/method/budget before calculating or viewing new scores.
    protocol = {'run_id':out.name,'created_at':datetime.now(timezone.utc).isoformat(),
                'source_sha256':'dccab305e72263ca36ae199678d724c01479f15d16bdd54a573a3b112bdd0f46',
                'scope':'One already-exposed human-development video; retrospective offline diagnostic, no adoption or independent test claim.',
                'hypothesis':'HSV changes may cover temporal neighborhoods missed by the frozen mobile boundary detector; appearance changes may also produce false alarms.',
                'method':'1fps existing original-PTS-selected images; RGB64x64 -> PIL HSV ->8x8x8 normalized histogram; adjacent L1 distance; top13 peaks, >=2s separation, score ties earliest.',
                'candidate_budget':13,'budget_basis':'Frozen mobile recorded prediction count for this clip, not optimized against references.',
                'tolerances_s':[1,3,5],'matching':'Original frozen_v3 earliest-feasible maximum-cardinality one-to-one matcher; shifts are not minimum-cost.',
                'contextual_boundary_rule':'Start of each new exact-label target-grid segment except0; synonym differences not manually merged.',
                'reference_status':'Existing personal human-reviewed development boundaries; known finer/brief-event granularity. Not semantic frame-label accuracy.',
                'models':'No new model calls; historical baseline/mobile predictions and completed contextual AI draft reused.',
                'timing_scope':'New HSV input JPEG read/resize/HSV/histogram/scoring only, excludes video decode, network/model, service queue and end-to-end.',
                'input_sha256':{'draft':sha(OLD/'contextual-label-draft.json'),'human_saved_results':sha(HUMAN/'results.json'),
                                'frozen_evaluator':sha(HUMAN/'source/05_ai50_evaluate.py'),'code':sha(Path(__file__))}}
    dump(out/'protocol.json', protocol)
    evaluator = ast.parse((HUMAN/'source/05_ai50_evaluate.py').read_text(encoding='utf-8'))
    functions = [n for n in evaluator.body if isinstance(n,ast.FunctionDef) and n.name in ('match_boundaries','counts_metric')]
    assert len(functions)==2
    namespace={}
    exec(compile(ast.Module(body=functions,type_ignores=[]),'<frozen-matching-functions>','exec'),namespace)
    match, counts = namespace['match_boundaries'], namespace['counts_metric']
    saved=read(HUMAN/'results.json')
    rows={k:next(r for r in v['per_clip'] if r['id']=='sha256-dccab305e722') for k,v in saved.items() if 'per_clip' in v}
    refs=rows['baseline']['references_s']
    assert rows['mobile']['references_s']==refs
    draft=read(OLD/'contextual-label-draft.json')
    assert draft['source']['video_sha256']==protocol['source_sha256']
    predictions={k:r['predictions_s'] for k,r in rows.items()}
    # Source is a nominal target-grid grouping, not an audited continuous-time segmentation.
    predictions['contextual_exact_label_grid']=[r['start_s'] for r in draft['segments'][1:]]
    request=read(Path(read(OLD/'protocol.json')['request_path']))
    before=time.perf_counter(); hist=[]
    for job in request['jobs']:
        p=Path(job['image_absolute_path']);assert sha(p)==job['frame_sha256']
        with Image.open(p) as image:
            hsv=np.asarray(image.convert('RGB').resize((64,64)).convert('HSV'),dtype=np.uint16)
        bins=(hsv//32).reshape(-1,3)
        h=np.bincount(bins[:,0]*64+bins[:,1]*8+bins[:,2],minlength=512).astype(np.float64)
        hist.append(h/h.sum())
    scores=[0.]+[float(np.abs(a-b).sum()) for a,b in zip(hist,hist[1:])]
    selected=[]
    for i in sorted(range(1,len(scores)-1),key=lambda i:(-scores[i],i)):
        if scores[i]>scores[i-1] and scores[i]>=scores[i+1] and all(abs(i-j)>=2 for j in selected):
            selected.append(i)
        if len(selected)==protocol['candidate_budget']:break
    hsv_seconds=time.perf_counter()-before
    predictions['hsv_top13_offline']=list(map(float,sorted(selected)))
    result=[]
    for method,pred in predictions.items():
        metrics={}
        for tolerance in protocol['tolerances_s']:
            pairs=match(pred,refs,tolerance); tp=len(pairs)
            metrics[str(tolerance)]=dict(counts(tp,len(pred)-tp,len(refs)-tp),pairs=pairs,
                                        missed_s=[r for r in refs if r not in {x[1] for x in pairs}],
                                        false_positives_s=[p for p in pred if p not in {x[0] for x in pairs}])
            if method in rows:
                assert all(abs(metrics[str(tolerance)][k]-v)<1e-12 for k,v in rows[method]['metrics'][str(tolerance)].items())
        result.append({'method':method,'predictions_s':pred,'candidate_count':len(pred),'metrics':metrics,
                       'latency_seconds':hsv_seconds if method=='hsv_top13_offline' else None})
    dump(out/'result.json',{'schema_version':'robotable.fixed-dev-diagnostic.v1','created_at':datetime.now(timezone.utc).isoformat(),
                           'protocol_sha256':sha(out/'protocol.json'),'references_s':refs,'runs':result,
                           'hsv_scores':scores,'timing_scope':protocol['timing_scope'],
                           'historical_metric_reproduction':'PASS at1/3/5seconds for both saved methods',
                           'new_model_calls':0,'quality_scope':'Boundary location agreement only; not ingredient/event semantic accuracy, no human review of new AI draft.',
                           'limitations':['One exposed selected source; descriptive diagnostic, no generalization or significance claim.',
                                          'Contextual labels and detector references differ in granularity; grid grouping may both omit events and split synonyms.',
                                          'HSV offline topK sees the whole clip. It is not an online latency benchmark.',
                                          'No model/provider/cost/latency equality across methods; unknown values remain null.']})
    print(json.dumps([{'method':r['method'],'metrics3':r['metrics']['3'],'latency_seconds':r['latency_seconds']} for r in result]))


if __name__=='__main__':
    main()
