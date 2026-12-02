"""Matched S2 coarse-category probe; no reference labels enter the prompt.

This is an exploratory three-video, single-repeat check, not full recipe accuracy.
"""
import argparse,base64,json,math,time,re
from pathlib import Path
import requests,numpy as np
from dotenv import dotenv_values
import run

DATA=run.HERE/'runs/20261016_initial';OUT=DATA/'s2'
CATEGORIES=['addition','manipulation','waiting_heating','stove_control','transfer_finish','other','unknown']
PROMPT='''Classify each numbered cooking-video image independently into one category.
addition: visible ingredient/oil/liquid/seasoning being added to the cooking vessel.
manipulation: stirring, mixing, turning, frying while actively moving food or utensils.
waiting_heating: vessel/food heating, simmering, waiting, empty vessel without active manipulation.
stove_control: hand visibly switching or adjusting stove/heat controls.
transfer_finish: plating, serving, removing food to finish, or switching stove off.
other: visible action outside these categories. unknown: insufficient visible evidence.
Use visible evidence, not an assumed recipe order. A stationary ingredient is not addition.
Return JSON only: {"frames":[{"index":0,"category":"addition"}]}, exactly one entry for every input index.
'''
def truth_category(label):
    x=label.casefold().strip()
    if x.startswith(('adding','add ','pouring','pour ')):return 'addition'
    if any(s in x for s in ['turning off','turn off','serving','plating','transferring','serve ','finish']):return 'transfer_finish'
    if any(s in x for s in ['turning on','turn on','adjusting','adjust heat']):return 'stove_control'
    if any(s in x for s in ['stir','mixing','cooking','flipping','saute','frying']):return 'manipulation'
    if any(s in x for s in ['preheat','heating','boiling','simmer','waiting','empty pan','empty wok']):return 'waiting_heating'
    return 'unknown'
def load_config():
    env=dotenv_values(run.ROOT.parent/'.env')
    if env.get('GEMINI_MODEL')!='gemini-3.8-flash' or env.get('GEMINI_THINKING_LEVEL')!='medium':raise RuntimeError('Configured model/thinking differs from authorized values; no fallback')
    if not env.get('GEMINI_API_KEY'):raise RuntimeError('GEMINI_API_KEY missing')
    return env
def image_at(video,t):
    video=run.input_path(video)
    cap=run.cv2.VideoCapture(str(video));cap.set(run.cv2.CAP_PROP_POS_MSEC,t*1000);ok,img=cap.read();cap.release()
    if not ok:raise RuntimeError('Cannot decode selected input')
    h,w=img.shape[:2];img=run.cv2.resize(img,(round(w*640/max(w,h)),round(h*640/max(w,h))))
    ok,data=run.cv2.imencode('.jpg',img,[run.cv2.IMWRITE_JPEG_QUALITY,85])
    return data.tobytes()
def call(frames,folder,env,max_output_tokens=4096,attempt_index=0):
    folder.mkdir(parents=True,exist_ok=False)
    parts=[{'text':PROMPT}];manifest=[]
    for i,(timestamp,img) in enumerate(frames):
        parts.extend([{'text':f'index={i}; video_time_s={timestamp:.3f}'},{'inlineData':{'mimeType':'image/jpeg','data':base64.b64encode(img).decode()}}])
        manifest.append({'index':i,'time_s':timestamp,'image_sha256':run.hashlib.sha256(img).hexdigest(),'image_bytes':len(img)})
    cfg={'temperature':0,'maxOutputTokens':max_output_tokens,'thinkingConfig':{'thinkingLevel':'MEDIUM'},'responseMimeType':'application/json'}
    run.dump(folder/'request_manifest.json',{'model':env['GEMINI_MODEL'],'thinking_level':'medium','prompt':PROMPT,'generation_config':cfg,'images':manifest})
    started=time.perf_counter()
    try:
        response=requests.post('https://generativelanguage.googleapis.com/v1beta/models/'+env['GEMINI_MODEL']+':generateContent',headers={'x-goog-api-key':env['GEMINI_API_KEY'],'Content-Type':'application/json'},json={'contents':[{'role':'user','parts':parts}],'generationConfig':cfg},timeout=180)
        body=response.json();run.dump(folder/'response.json',body)
        receipt={'requested_model':env['GEMINI_MODEL'],'actual_model':body.get('modelVersion'),'thinking_level':'medium','elapsed_s':time.perf_counter()-started,'http_status':response.status_code,'usage':body.get('usageMetadata'),'attempt_index':attempt_index,'validated':False}
        run.dump(folder/'receipt.json',receipt)
        if response.status_code!=200:
            receipt['error_code']=body.get('error',{}).get('status');run.dump(folder/'receipt.json',receipt);raise RuntimeError('API call failed; see receipt, no fallback: '+str(response.status_code))
        texts=[p.get('text','') for c in body.get('candidates',[]) for p in c.get('content',{}).get('parts',[]) if not p.get('thought')]
        parsed=json.loads(''.join(texts));rows=parsed['frames']
        assert len(rows)==len(frames) and {r['index'] for r in rows}==set(range(len(frames))) and all(r['category'] in CATEGORIES for r in rows)
        assert receipt['actual_model'] and receipt['actual_model'].startswith('gemini-3.8-flash'),'Unexpected actual model'
        receipt['validated']=True;run.dump(folder/'receipt.json',receipt)
        return [r['category'] for r in sorted(rows,key=lambda r:r['index'])],receipt
    except Exception as exc:
        safe=str(exc).replace(env['GEMINI_API_KEY'],'[redacted]')
        run.dump(folder/'failure.json',{'type':type(exc).__name__,'error':safe,'usage':'see receipt if available; otherwise unavailable'})
        raise RuntimeError(safe) from None
def main(probe=False,finalists=False):
    env=load_config();protocol=json.loads((DATA/'protocol.json').read_text(encoding='utf-8'));items=protocol['inputs'];OUT.mkdir(exist_ok=True)
    if probe:
        v=next(x for x in items if x['id']=='42eb79bb7b8d')
        labels,receipt=call([(0.,image_at(run.ROOT/v['video'],0))],OUT/'api_probe',env)
        print(json.dumps({'validated':receipt['validated'],'actual_model':receipt['actual_model'],'usage':receipt['usage']}));return
    classic=json.loads((DATA/'results.json').read_text(encoding='utf-8'))['rows'];embed=DATA/'embedding/results.json'
    rows=classic+(json.loads(embed.read_text(encoding='utf-8'))['rows'] if embed.exists() else [])
    # Predeclared main candidates, not a search over every ablation.
    main=['hsv_full','lab_tw5','pmsc_full_w5','clip_tw5','dino_tw5'];dev={}
    for m in main:
        rr=[r for r in rows if r['method']==m and r['split']=='development' and r['frames_per_second_budget']==.5]
        if len(rr)==2:dev[m]=sum(r['boundary_observed'] for r in rr)/sum(r['n_boundaries'] for r in rr)
    if finalists and len(dev)!=len(main):raise RuntimeError('Finalist selection requires both development videos for every predeclared main method')
    shortlist=sorted(dev,key=lambda m:(-dev[m],m))[:2];methods=['uniform']+shortlist
    reused=[]
    if finalists:
        original=json.loads((DATA/'s2/summary.json').read_text(encoding='utf-8'));reused=[m for m in methods if m in original['methods']];methods=[m for m in methods if m not in reused]
    chosen=[v for v in items if v['id'] in ['dccab305e722','ca2f567d41c9','4dfe8fdaf17a']]
    if (OUT/'protocol.json').exists():
        frozen=json.loads((OUT/'protocol.json').read_text(encoding='utf-8'));methods=frozen['methods'];chosen=[v for v in items if v['id'] in frozen['videos']]
        reused=frozen.get('reused_methods_from_initial_s2',[])
        if 'comparison_methods' in frozen:shortlist=frozen['comparison_methods'][1:]
        with (OUT/'resume_events.jsonl').open('a',encoding='utf-8') as stream:stream.write(json.dumps({'event':'resume_preserving_original_shortlist','source_sha256':run.sha(Path(__file__)),'retry_policy':'preserve failed response and usage; same model/thinking; retry output cap 8192 then 16384; cache valid calls'})+'\n')
    else:run.dump(OUT/'protocol.json',{'model':env['GEMINI_MODEL'],'thinking':'medium','methods':methods,'reused_methods_from_initial_s2':reused,'comparison_methods':['uniform']+shortlist,'shortlist_development_scores':dev,'selection_scope':'all five predeclared main candidates complete on development' if finalists else 'main methods available with both development videos completed at freeze time; does not claim best among unfinished methods','videos':[v['id'] for v in chosen],'budget_fps':.25,'batch_size':12,'repeat':1,'coarse_category_mapping':'truth_category in s2_probe.py; heuristic proxy, not full recipe label accuracy','prompt':PROMPT,'script_sha256':run.sha(Path(__file__))})
    results=[];receipts=[]
    for v in chosen:
        for method in methods:
            selection_path=DATA/'selections'/v['id']/f'{method}_0.25.json'
            if finalists and not selection_path.exists():
                print('Waiting for frozen embedding selection: '+v['id']+' / '+method,flush=True)
                while not selection_path.exists():time.sleep(30)
            selection=json.loads(selection_path.read_text(encoding='utf-8'));times=selection['times_s'];pred=[]
            for b in range(0,len(times),12):
                folder=OUT/'calls'/v['id']/method/f'{b//12:03d}'
                attempts=[folder,folder/'attempt_01',folder/'attempt_02'];valid=None
                for attempt in attempts:
                    if (attempt/'receipt.json').exists() and json.loads((attempt/'receipt.json').read_text(encoding='utf-8')).get('validated'):valid=attempt;break
                    # Recover usage for the first interrupted parser failure without inventing elapsed time.
                    if (attempt/'response.json').exists() and not (attempt/'receipt.json').exists():
                        raw=json.loads((attempt/'response.json').read_text(encoding='utf-8'))
                        run.dump(attempt/'receipt.json',{'requested_model':env['GEMINI_MODEL'],'actual_model':raw.get('modelVersion'),'thinking_level':'medium','elapsed_s':None,'http_status':200,'usage':raw.get('usageMetadata'),'validated':False,'recovered_from_saved_response':True})
                if valid:
                    raw=json.loads((valid/'response.json').read_text(encoding='utf-8'));parts=raw['candidates'][0]['content']['parts'];parsed=json.loads(''.join(p.get('text','') for p in parts if not p.get('thought')));labels=[r['category'] for r in sorted(parsed['frames'],key=lambda r:r['index'])];receipt=json.loads((valid/'receipt.json').read_text(encoding='utf-8'))
                else:
                    frames=[(t,image_at(run.ROOT/v['video'],t)) for t in times[b:b+12]]
                    for ai,attempt in enumerate(attempts):
                        if attempt.exists():continue
                        try:labels,receipt=call(frames,attempt,env,[4096,8192,16384][ai],ai);break
                        except RuntimeError:
                            if ai==2:raise
                    else:raise RuntimeError('All recorded attempts failed; no automatic model fallback')
                pred.extend(labels);receipts.append(receipt)
            grid=np.arange(0,v['duration_s'],.5);truth=[]
            for t in grid:
                s=next((s for s in v['segments'] if s['start_s']<=t<s['end_s']),None);truth.append(truth_category(s['label']) if s else 'unknown')
            # Last observed category carried forward. Same reconstruction for all methods.
            idx=np.clip(np.searchsorted(times,grid,side='right')-1,0,len(times)-1);restored=np.array(pred)[idx];gt=np.array(truth);valid=gt!='unknown'
            ious={cat:float(np.sum((restored==cat)&(gt==cat)&valid)/np.sum(((restored==cat)|(gt==cat))&valid)) for cat in CATEGORIES if cat!='unknown' and np.any(((restored==cat)|(gt==cat))&valid)}
            result={'video_id':v['id'],'method':method,'selected_frames':len(times),'valid_reference_grid_points':int(valid.sum()),'accuracy':float(np.mean(restored[valid]==gt[valid])),'macro_iou':float(np.mean(list(ious.values()))),'per_category_iou':ious}
            results.append(result);run.dump(OUT/'predictions'/v['id']/f'{method}.json',{'times_s':times,'predictions':pred,'result':result});print(json.dumps(result),flush=True)
            run.dump(OUT/'results.json',{'results':results,'receipts':receipts,'status':'running'})
    receipts=[json.loads(p.read_text(encoding='utf-8')) for p in sorted((OUT/'calls').rglob('receipt.json'))]
    counts={k:sum(r['usage'][k] for r in receipts) if all(r.get('usage') is not None and k in r['usage'] for r in receipts) else None for k in ['promptTokenCount','candidatesTokenCount','thoughtsTokenCount','totalTokenCount']}
    summary={'status':'completed','videos':len(chosen),'methods':methods,'reused_methods_from_initial_s2':reused,'comparison_methods':['uniform']+shortlist,'calls':len(receipts),'successful_batches':sum(r['validated'] for r in receipts),'failed_attempts':sum(not r['validated'] for r in receipts),'model':'gemini-3.8-flash','thinking':'medium','usage':counts,'missing_usage_calls':sum(r.get('usage') is None for r in receipts),'results':results,'limitation':'3 videos, 1 repeat, heuristic coarse taxonomy; not full recipe accuracy or final ranking; output-cap retries preserved and included in usage; reused original baseline calls are not billed or counted again'}
    run.dump(OUT/'summary.json',summary);run.dump(OUT/'results.json',{'results':results,'receipts':receipts,'status':'completed'})
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--probe',action='store_true');p.add_argument('--finalists',action='store_true');args=p.parse_args()
    if args.finalists:OUT=DATA/'s2_finalists'
    main(args.probe,args.finalists)
