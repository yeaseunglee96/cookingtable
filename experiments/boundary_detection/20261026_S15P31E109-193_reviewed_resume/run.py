"""Read-only reference validation, frozen CUDA replay, then grouped calibration.

Only explicit reviewed segments enter the development diagnostic. No provider calls.
Historical modules are parsed for named pure functions; their top-level code never runs.
"""
import argparse
import ast
import csv
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import platform
import shutil
import subprocess
import time
import traceback
import numpy as np
import torch
from torch import nn
from torch.nn import functional as F

H = Path(__file__).resolve().parent
R = H.parents[2]
P = H.with_name('20261026_S15P31E109-193_human_dev')
FROZEN = P/'runs/frozen_v3'
OLD = H.with_name('20261022_S15P31E109-134_ai50_best_embedding_signals')
LOCAL = H.with_name('20261026_S15P31E109-193_local_research')

def now(): return datetime.now(timezone.utc).isoformat()
def read(path): return json.loads(Path(path).read_text('utf-8-sig'))
def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for chunk in iter(lambda: f.read(1048576), b''): h.update(chunk)
    return h.hexdigest()
def dump(path, value):
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix+'.tmp')
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False), 'utf-8')
    tmp.replace(path)
def extract(path, names, ns):
    tree = ast.parse(Path(path).read_text('utf-8-sig'))
    nodes = [n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.ClassDef)) and n.name in names]
    assert {n.name for n in nodes} == set(names)
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(path), 'exec'), ns)

NS = {'np':np, 'torch':torch, 'nn':nn, 'F':F}
extract(OLD/'ai50_model.py', ['merged_coverage','interval_mask','eligible_boundaries'], NS)
extract(OLD/'ai50_evaluate.py', ['peaks','match_boundaries','counts_metric','short_boundaries'], NS)
extract(LOCAL/'run.py', ['Head'], NS)

def metric(items, method, threshold, nms_s, prominence=0.):
    totals = {str(t):[0,0,0] for t in (1,3,5)}; rows=[]; short_n=short_miss=eligible=0
    for i in items:
        scores=i[method].copy()
        if prominence:
            padded=np.pad(scores,2,mode='edge')
            local_min=np.min(np.lib.stride_tricks.sliding_window_view(padded,5),axis=1)
            scores[scores-local_min<prominence]=-1
        pred=NS['peaks'](i['times'],scores,i['mask'],threshold,nms_s)
        row={'id':i['id'],'oid':i['oid'],'review_path':i['review_path'],'predictions_s':pred,'references_s':i['bounds'],'metrics':{}}
        short=NS['short_boundaries'](i['meta']); short_n+=len(short); eligible+=int(i['mask'].sum())
        for tol in (1,3,5):
            pairs=NS['match_boundaries'](pred,i['bounds'],tol)
            nums=[len(pairs),len(pred)-len(pairs),len(i['bounds'])-len(pairs)]
            totals[str(tol)]=[a+b for a,b in zip(totals[str(tol)],nums)]
            row['metrics'][str(tol)]=NS['counts_metric'](*nums)
            if tol==3:
                mp={x for x,y in pairs}; mr={y for x,y in pairs}
                row['false_positives_s']=[x for x in pred if x not in mp]
                row['missed_s']=[x for x in i['bounds'] if x not in mr]
                short_miss+=sum(x not in mr for x in short)
        rows.append(row)
    return {'micro':{t:NS['counts_metric'](*v) for t,v in totals.items()},'per_clip':rows,
            'fp_per_eligible_minute':totals['3'][1]/max(eligible/60,1e-9),
            'short_reference_count':short_n,'short_missed':short_miss,
            'short_omission_rate':short_miss/short_n if short_n else None,
            'threshold':threshold,'nms_s':nms_s,'prominence':prominence}

def load(out, verify_media):
    protocol=read(FROZEN/'protocol.json')
    for relative,digest in protocol['source_sha256'].items():
        if Path(relative).name in ('ai50_model.py','ai50_evaluate.py') or relative.replace('\\','/').endswith('193_local_research/run.py'):
            assert sha(R/relative)==digest, 'historical function source changed: '+relative
    assert sha(R/'Dataset/manifest.csv')==protocol['manifest_sha256']
    with (R/'Dataset/manifest.csv').open(encoding='utf-8-sig',newline='') as f: rows=list(csv.DictReader(f))
    receipts={x['id']:x for x in read(FROZEN/'extraction_receipts.json')}
    items=[]; checks=[]; excluded=[]
    for row in rows:
        for field,hfield in [('annotation_path','annotation_sha256'),('review_path','review_sha256'),('audit_path','audit_sha256')]:
            assert sha(R/row[field])==row[hfield], (row['oid'],row[field])
        with (R/row['annotation_path']).open(encoding='utf-8-sig',newline='') as f: segs=[{'start_s':float(x['start_s']),'end_s':float(x['end_s']),'label':x['label']} for x in csv.DictReader(f)]
        review=next(x for x in read(R/row['review_path'])['videos'] if x['sha256']==row['oid'].removeprefix('sha256:'))['annotation']
        assert review['author']==row['annotator'] and len(review['segments'])==len(segs)
        for n,(a,b) in enumerate(zip(review['segments'],segs)):
            if a.get('reviewed') is not True:
                excluded.append({'oid':row['oid'],'label_path':row['review_path'],'segment_index':n,'reviewed':a.get('reviewed')})
            assert a['label']==b['label'] and all(abs(a[k]-b[k])<=.0011 for k in ('start_s','end_s'))
        if excluded:
            dump(out/'unchecked_or_ambiguous.json',excluded)
            raise ValueError('Historical full-cohort cache cannot be reused without rebuilding mask for unchecked segments')
        assert len(segs)==int(row['segment_count'])
        assert all(s['end_s']>s['start_s']>=0 for s in segs)
        assert all(a['end_s']<=b['start_s']+1e-7 for a,b in zip(segs,segs[1:]))
        bounds=[b['start_s'] for a,b in zip(segs,segs[1:]) if abs(a['end_s']-b['start_s'])<1e-7]
        meta={'duration_s':float(row['duration_s']),'segments':segs,'boundary_times_s':bounds,'unknown_intervals_closed_s':[]}
        feature=FROZEN/'features'/(row['video_id']+'.npz')
        assert sha(feature)==receipts[row['video_id']]['feature_sha256']
        with np.load(feature,allow_pickle=False) as z: z={k:z[k].copy() for k in z.files}
        mask=NS['interval_mask'](z['support_intervals_s'],meta)&z['difference_valid']
        np.testing.assert_array_equal(mask,z['evaluation_mask'])
        media_path=R/row['path']; is_pointer=media_path.stat().st_size<200
        media_sha=sha(media_path) if verify_media and not is_pointer else None
        media_status='full_sha256_verified'
        if verify_media:
            if is_pointer:
                pointer=media_path.read_text('utf-8')
                assert 'version https://git-lfs.github.com/spec/v1' in pointer
                assert ('oid '+row['oid']) in pointer and ('size '+row['file_size']) in pointer
                media_status='lfs_pointer_identity_only_original_bytes_unavailable'
            else:
                assert media_sha==row['oid'].removeprefix('sha256:'), {'oid':row['oid'],'media_path':row['path'],'actual_sha256':media_sha,'actual_bytes':media_path.stat().st_size,'expected_bytes':int(row['file_size'])}
        # Unknown provenance is ONE conservative group; do not invent independent captures.
        group=('url:'+row['source_url']) if row['source_url'] else 'unknown_source_all'
        items.append({'id':row['video_id'],'oid':row['oid'],'review_path':row['review_path'],'annotation_path':row['annotation_path'],
                      'group':group,'meta':meta,'bounds':NS['eligible_boundaries'](meta).tolist(),
                      'times':z['timestamps_s'],'mask':mask,'baseline':z['baseline_scores'],'mobile':z['mobile_scores'],'difference':z['difference'],'valid':z['difference_valid']})
        checks.append({'id':row['video_id'],'oid':row['oid'],'author':row['annotator'],'review_path':row['review_path'],
                       'reviewed_segments':len(segs),'feature_sha256':sha(feature),'media_sha256':media_sha,'media_status':media_status,'group':group})
    dump(out/'input_checks.json',checks)
    return items,protocol

def event(out, kind, artifact, observed, **extra):
    obj={'event_id':out.name+'-'+kind,'occurred_at':now(),'producer_thread':None,
         'jira_key':'S15P31E109-193','kind':kind,'run_id':out.name,'attempt_id':'attempt001',
         'code_identity':{'run_py_sha256':sha(__file__)},'artifact_path':str(artifact.relative_to(R)).replace('\\','/'),
         'artifact_sha256':sha(artifact),'observed':observed,'interpretation':None,
         'validation_scope':extra.pop('validation_scope',None),'open_question':None,'recipient_role':['spring_db','git_jira'],
         'unknown_reason':{'producer_thread':'current thread ID unavailable in environment'},**extra}
    dump(out/'events'/(kind+'.json'),obj)

def diagnose(out, items, protocol):
    result={}
    original=read(FROZEN/'results.json')
    for method in ('baseline','mobile'):
        sel=protocol['model_freeze'][method+'_selection']
        result[method]=metric(items,method,sel['threshold'],sel['nms_s'])
        assert result[method]['micro']==original[method]['micro']
        for new,old in zip(result[method]['per_clip'],original[method]['per_clip']):
            assert new['id']==old['id'] and new['predictions_s']==old['predictions_s'] and new['references_s']==old['references_s']
    dump(out/'baseline_replay.json',result)
    # CUDA-only frozen head replay: no fitting, no new predictions on final test inputs.
    assert torch.cuda.is_available(),'CUDA required for frozen replay; CPU metric diagnostic remains preserved'
    torch.set_num_threads(4); torch.backends.cudnn.benchmark=False; torch.backends.cudnn.deterministic=True
    torch.backends.cuda.matmul.allow_tf32=False; torch.backends.cudnn.allow_tf32=False
    ckpath=LOCAL/'runs/night_v1/trials/trial001/checkpoint.pt'
    assert sha(ckpath)==protocol['model_freeze']['baseline_checkpoint_sha256']
    ck=torch.load(ckpath,map_location='cpu',weights_only=False)
    model=NS['Head'](len(ck['mean']),ck['spec']).cuda().eval(); model.load_state_dict(ck['state_dict'])
    replay=[]
    with torch.inference_mode():
        model(torch.zeros(1,len(ck['mean']),32,device='cuda')); torch.cuda.synchronize()
        for i in items:
            d=np.column_stack([i['difference'],i['valid']]).astype(np.float32)
            dx=np.column_stack([d,np.r_[np.zeros_like(d[:1]),np.abs(np.diff(d,axis=0))]])
            torch.cuda.reset_peak_memory_stats(); torch.cuda.synchronize(); start=time.perf_counter()
            x=torch.from_numpy(np.clip((dx-ck['mean'])/ck['std'],-10,10).T.copy())[None].cuda()
            y=torch.sigmoid(model(x))[0].cpu().numpy(); torch.cuda.synchronize()
            elapsed=time.perf_counter()-start
            delta=float(np.max(np.abs(y-i['baseline'])))
            sel=protocol['model_freeze']['baseline_selection']
            same=NS['peaks'](i['times'],y,i['mask'],sel['threshold'],sel['nms_s'])==result['baseline']['per_clip'][len(replay)]['predictions_s']
            replay.append({'id':i['id'],'max_abs_score_error':delta,'prediction_times_equal':same,'head_s':elapsed,'peak_allocated_bytes':torch.cuda.max_memory_allocated()})
    dump(out/'cuda_replay.json',{'records':replay,'scope':'cached difference -> normalize -> transfer -> frozen TCN -> sigmoid -> CPU; excludes decode/encoder/cache I/O/startup',
                               'all_predictions_equal':all(r['prediction_times_equal'] for r in replay),'max_score_error':max(r['max_abs_score_error'] for r in replay)})
    assert all(r['prediction_times_equal'] for r in replay)
    # This diagnostic categorizes numerical failure modes; no visual/semantic claim.
    failures={}
    for method,res in result.items():
        fp=[]; fn=[]
        for i,r in zip(items,res['per_clip']):
            for t in r['false_positives_s']:
                k=int(np.argmin(abs(i['times']-t)))
                fp.append({'id':i['id'],'oid':i['oid'],'label_path':i['review_path'],'time_s':t,
                           'nearest_ref_s':min((abs(t-x) for x in i['bounds']),default=None),
                           'score':float(i[method][k]),'local_prominence':float(i[method][k]-min(i[method][max(0,k-2):k+3]))})
            for t in r['missed_s']:
                vicinity=abs(i['times']-t)<=3
                cand=NS['peaks'](i['times'],i[method],i['mask'],0,1)
                fn.append({'id':i['id'],'oid':i['oid'],'label_path':i['review_path'],'time_s':t,
                           'max_score_within_3s':float(i[method][vicinity].max()) if vicinity.any() else None,
                           'has_unthresholded_peak_within_3s':any(abs(t-x)<=3 for x in cand)})
        failures[method]={'false_positives':fp,'false_negatives':fn,
                          'fp_low_prominence_01':sum(r['local_prominence']<.1 for r in fp),
                          'fp_near_ref_within_6s':sum(r['nearest_ref_s'] is not None and r['nearest_ref_s']<=6 for r in fp),
                          'fn_no_local_peak':sum(not r['has_unthresholded_peak_within_3s'] for r in fn)}
    dump(out/'failure_diagnosis.json',failures)
    event(out,'diagnostic_complete',out/'failure_diagnosis.json',{'baseline_micro':{k:v['micro']['3'] for k,v in result.items()},'cuda_replay_equal':True},validation_scope='16 reviewed development clips; cached metrics plus frozen TCN CUDA replay only')

def compare(out,items,protocol,parent):
    assert read(parent/'completion.json')['status']=='COMPLETE'
    # Small family justified by prior numerical FP diagnostic, never final-test tuned.
    configs=[]
    for method in ('baseline','mobile'):
        sel=protocol['model_freeze'][method+'_selection']; th=float(sel['threshold']); nms=float(sel['nms_s'])
        for offset in (-.1,0,.1,.2):
            for gap in (2.,nms):
                configs.append({'method':method,'threshold':round(max(.05,min(.95,th+offset)),6),'nms_s':gap,'prominence':0.})
    groups=sorted({i['group'] for i in items})
    dump(out/'selection_protocol.json',{'parent_diagnostic':str(parent.relative_to(R)),'parent_diagnostic_sha256':sha(parent/'failure_diagnosis.json'),
        'configs':configs,'groups':groups,'split':'leave-one-observed-source-group-out; unknown source clips form one group',
        'selection':'maximize fit micro F1 at ±3s, then precision, recall, higher threshold; fixed 16-config family; stable family order breaks remaining ties',
        'rationale':'FP333/280 but FN96/96; low-prominence FP only4/0 so prominence filtering rejected. Test limited score calibration; NMS2 vs frozen3 measures short-boundary tradeoff, never expand suppression beyond3s.',
        'exposure':'all development references previously exposed; group-CV is internal robustness only, not an independent final test',
        'training':'no new encoder/head weights; calibration only','same_masks_matching':True,'final_test_opened':False})
    folds=[]; combined=[]; chosen=[]
    for group in groups:
        fit=[i for i in items if i['group']!=group]; held=[i for i in items if i['group']==group]
        scored=[]
        for cfg in configs:
            m=metric(fit,**cfg)['micro']['3']; scored.append((cfg,m))
        cfg,m=max(scored,key=lambda x:(x[1]['f1'],x[1]['precision'],x[1]['recall'],-x[0]['prominence'],x[0]['threshold']))
        held_result=metric(held,**cfg); combined.extend(held_result['per_clip']); chosen.append(cfg)
        folds.append({'held_group':group,'fit_ids':[i['id'] for i in fit],'held_ids':[i['id'] for i in held],'selected':cfg,'fit_metric':m,'held_result':held_result,'fit_candidates':[{'config':c,'metric':m} for c,m in scored]})
    aggregate={str(t):NS['counts_metric'](*(sum(r['metrics'][str(t)][k] for r in combined) for k in ('tp','fp','fn'))) for t in (1,3,5)}
    dump(out/'group_cv.json',{'micro':aggregate,'folds':folds,'per_clip':combined,'short_reference_count':sum(len(NS['short_boundaries'](i['meta'])) for i in items),
        'short_missed':sum(sum(t in r['missed_s'] for t in NS['short_boundaries'](i['meta'])) for i in items for r in combined if r['id']==i['id']),
        'fp_per_eligible_minute':aggregate['3']['fp']/(sum(int(i['mask'].sum()) for i in items)/60)})
    event(out,'comparison_complete',out/'group_cv.json',{'micro':aggregate,'fold_count':len(folds),'promotion_allowed':False},validation_scope='internal source-group heldout calibration on already exposed development cohort; no new fitting or final evaluation')

def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--run',required=True); ap.add_argument('--phase',choices=['diagnose','compare','train'],required=True); ap.add_argument('--parent'); ap.add_argument('--supersedes'); args=ap.parse_args()
    assert Path(args.run).name==args.run
    out=H/'runs'/args.run; out.mkdir(parents=True,exist_ok=False)
    stage='initializing'
    try:
        source=[Path(__file__),OLD/'ai50_model.py',OLD/'ai50_evaluate.py',LOCAL/'run.py']
        for n,p in enumerate(source):
            (out/'source').mkdir(exist_ok=True); shutil.copyfile(p,out/'source'/f'{n:02}_{p.name}')
        env={'at':now(),'python':platform.python_version(),'executable':__import__('sys').executable,'platform':platform.platform(),'torch':torch.__version__,'numpy':np.__version__,'cuda_runtime':torch.version.cuda,'cuda_available':torch.cuda.is_available(),
             'device':torch.cuda.get_device_name(0) if torch.cuda.is_available() else None,'device_memory_bytes':torch.cuda.get_device_properties(0).total_memory if torch.cuda.is_available() else None,
             'nvidia_smi':subprocess.run(['nvidia-smi'],capture_output=True,text=True).stdout,'precision':'FP32, TF32 disabled for replay','new_packages_installed':0}
        dump(out/'environment.json',env)
        dump(out/'protocol.json',{'at':now(),'phase':args.phase,'jira':'S15P31E109-193','git_head':subprocess.check_output(['git','rev-parse','HEAD'],cwd=R,text=True).strip(),
             'git_dirty_paths':subprocess.check_output(['git','status','--short'],cwd=R,text=True).splitlines(),'source_sha256':{str(p.relative_to(R)):sha(p) for p in source},
             'resume_from':{'path':str((P/'research_stop.json').relative_to(R)),'sha256':sha(P/'research_stop.json'),'state':read(P/'research_stop.json')},
             'parent_run':args.parent,'supersedes_failed_run':args.supersedes,'media_validation':'actual media SHA when hydrated; LFS pointer oid/size only otherwise, no decode claim','authorization':'2026-10-26 coordinator relayed explicit user local research resume','budget':'16 development clips; diagnose one frozen TCN replay; compare at most16 configs/fold; train2 predeclared target-width candidates x6 folds x300 steps, seed193',
             'reference_policy':'explicit segment reviewed:true only; author-separated; original files read-only','direct_api_calls':0,'agy_calls':0,'runpod_calls':0,'final_test_opened':False,'promotion_allowed':False})
        event(out,'resume_started',out/'protocol.json',{'phase':args.phase,'previous_stop_preserved':True})
        stage='input_validation'; items,protocol=load(out,True)
        stage=args.phase
        if args.phase=='diagnose': diagnose(out,items,protocol)
        elif args.phase=='compare': compare(out,items,protocol,H/'runs'/args.parent)
        else:
            import train_heads
            train_heads.run(out,items,protocol,H/'runs'/args.parent)
        dump(out/'completion.json',{'at':now(),'status':'COMPLETE','phase':args.phase,'promotion_allowed':False,'research_complete':False})
        print(json.dumps({'status':'COMPLETE','run':args.run,'phase':args.phase}),flush=True)
    except Exception:
        dump(out/'failure.json',{'at':now(),'stage':stage,'traceback':traceback.format_exc(),'status':'FAILED','checkpoint':None,'checkpoint_reason':'no new weight training; immutable run restart only'})
        event(out,'attempt_failed',out/'failure.json',{'stage':stage},validation_scope='failure receipt only; no completion claim')
        raise

if __name__=='__main__': main()
