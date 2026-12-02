"""Fixed-rule fusion of KTS, optical-flow, and object-crop appearance cues.

The fusion rule does not use ground truth. CLIP state cue is an appearance
proxy, not a trained object-state-change model. No external VLM is called.
"""
import json
from pathlib import Path

import cv2
import numpy as np
import torch
from PIL import Image
from transformers import CLIPModel, CLIPProcessor

from reproduce_adaptive_sampling import GT, metrics
from reproduce_kts import kts

ROOT=Path(__file__).parent
VIDEO=Path(r'C:\Users\SSAFY\SSAFY\S15P31E109\video\U84grB8u_-k.mp4')
TIMES=np.arange(3,134)


def crop_features():
    cap=cv2.VideoCapture(str(VIDEO))
    images=[]
    for t in TIMES:
        cap.set(cv2.CAP_PROP_POS_MSEC,int(t*1000))
        ok,frame=cap.read()
        if not ok:raise RuntimeError(f'frame {t} missing')
        # The object-centric pan interior is in the left caption-free area.
        rgb=cv2.cvtColor(frame[35:245,85:330],cv2.COLOR_BGR2RGB)
        images.append(Image.fromarray(rgb))
    cap.release()
    processor=CLIPProcessor.from_pretrained('openai/clip-vit-base-patch32',local_files_only=True)
    model=CLIPModel.from_pretrained('openai/clip-vit-base-patch32',local_files_only=True).eval()
    features=[]
    with torch.inference_mode():
        for i in range(0,len(images),16):
            inputs=processor(images=images[i:i+16],return_tensors='pt')
            vec=model.get_image_features(**inputs)
            if hasattr(vec,'pooler_output'):vec=vec.pooler_output
            features.append(torch.nn.functional.normalize(vec,dim=-1).cpu().numpy())
    return np.concatenate(features).astype(np.float64)


def state_scores(features):
    score=np.zeros(len(features))
    # Compare 3-second pre/post views, leaving out the boundary frame.
    for i in range(3,len(features)-3):
        pre=features[i-3:i].mean(axis=0)
        post=features[i+1:i+4].mean(axis=0)
        score[i]=max(0.,1.-float(pre@post/(np.linalg.norm(pre)*np.linalg.norm(post))))
    return score


def top_peaks(times,score,n=20,gap=3):
    local=[i for i in range(1,len(score)-1) if score[i]>=score[i-1] and score[i]>=score[i+1]]
    chosen=[]
    for i in sorted(local,key=lambda i:-score[i]):
        t=float(times[i])
        if all(abs(t-c[0])>=gap for c in chosen):chosen.append((t,float(score[i])))
        if len(chosen)==n:break
    return chosen


def kts_ranked(features):
    times=[int(TIMES[i]) for i in kts(features,20)]
    ranked=[]
    for t in times:
        i=t-int(TIMES[0]);a=max(0,i-2);b=min(len(features)-1,i+2)
        score=max(0.,1.-float(features[a]@features[b]))
        ranked.append((float(t),score))
    return sorted(ranked,key=lambda x:-x[1])


def fused_ranked(streams):
    # Reciprocal ranks make heterogeneous signals comparable without
    # choosing weights using the video's labels. Nearby proposals vote for
    # one temporal cluster; consensus receives a small fixed bonus.
    pool=[]
    for source,ranked in streams.items():
        for rank,(t,raw) in enumerate(ranked,1):
            pool.append({'t':float(t),'source':source,'rank':rank,
                         'weight':1./(rank+2),'raw':float(raw)})
    pool.sort(key=lambda x:x['t'])
    clusters=[]
    for item in pool:
        if clusters and item['t']-clusters[-1][-1]['t']<=2:
            clusters[-1].append(item)
        else:clusters.append([item])
    scored=[]
    for items in clusters:
        by_source={}
        for item in items:
            s=item['source']
            if s not in by_source or item['weight']>by_source[s]['weight']:
                by_source[s]=item
        votes=list(by_source.values())
        value=max(v['weight'] for v in votes)+0.4*sum(v['weight'] for v in votes)
        t=sum(v['t']*v['weight'] for v in votes)/sum(v['weight'] for v in votes)
        scored.append({'t_s':round(t,2),'fusion_score':value,
                       'sources':sorted(by_source),'items':votes})
    return sorted(scored,key=lambda x:-x['fusion_score'])


def choose(ranked,n,gap=3):
    selected=[]
    for item in ranked:
        if all(abs(item['t_s']-v['t_s'])>=gap for v in selected):
            selected.append(item)
        if len(selected)==n:break
    return sorted(selected,key=lambda x:x['t_s'])


def conservative_expand(base,streams,n,gap=3):
    # Keep the established 12 KTS boundaries and spend any extra budget on
    # novel motion / object-appearance proposals. This preserves the baseline.
    selected=[{'t_s':float(t),'sources':['kts']} for t in base]
    extras=[]
    for source in ['motion','object_appearance']:
        for rank,(t,raw) in enumerate(streams[source],1):
            extras.append((1./(rank+2),float(t),source))
    for _,t,source in sorted(extras,key=lambda x:-x[0]):
        if all(abs(t-v['t_s'])>=gap for v in selected):
            selected.append({'t_s':t,'sources':[source]})
        if len(selected)==n:break
    return sorted(selected,key=lambda x:x['t_s'])


def main():
    all_features=np.load(ROOT/'clip_masked_1fps.npy').astype(np.float64)
    cache=ROOT/'object_crop_clip_1fps.npy'
    if cache.exists():
        state_features=np.load(cache).astype(np.float64)
    else:
        state_features=crop_features()
        np.save(cache,state_features)
    state=state_scores(state_features)
    flow=json.loads((ROOT/'flow_boundary_results.json').read_text(encoding='utf-8'))
    flow_signal=flow['signal']
    flow_t=np.array([x['t_s'] for x in flow_signal])
    flow_s=np.array([x['score'] for x in flow_signal])
    streams={'kts':kts_ranked(all_features),
             'motion':top_peaks(flow_t,flow_s),
             'object_appearance':top_peaks(TIMES,state)}
    ranked=fused_ranked(streams)
    result={'video':str(VIDEO),'ground_truth_action_onsets_s':GT,
            'selection_used_ground_truth':False,
            'method':'fixed reciprocal-rank fusion of KTS, motion peaks, and pan-interior pre/post CLIP appearance; no trained OSC detector or VLM verification',
            'streams':{k:[{'t_s':t,'raw_score':s} for t,s in v] for k,v in streams.items()},
            'ranked_clusters':ranked,'conditions':{}}
    for n in [12,16,20]:
        selected=choose(ranked,n)
        pred=[v['t_s'] for v in selected]
        result['conditions'][str(n)]={'candidates_s':pred,
            'selected_clusters':selected,**metrics(pred)}
    kts12=[int(TIMES[i]) for i in kts(all_features,12)]
    result['conservative_expansion']={}
    for n in [16,20]:
        selected=conservative_expand(kts12,streams,n)
        pred=[v['t_s'] for v in selected]
        result['conservative_expansion'][str(n)]={'candidates_s':pred,
            'selected':selected,**metrics(pred)}
    for n in [12,16,20]:
        pred=[int(TIMES[i]) for i in kts(all_features,n)]
        result[f'kts_{n}']={'candidates_s':pred,**metrics(pred)}
    result['state_only']={}
    for n in [12,20]:
        pred=sorted(t for t,_ in streams['object_appearance'][:n])
        result['state_only'][str(n)]={'candidates_s':pred,**metrics(pred)}
    (ROOT/'fusion_boundary_results.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    for n,c in result['conditions'].items():print('fusion',n,c['matched'],c['missed_gt'],c['candidates_s'])
    for n in [12,16,20]:
        c=result[f'kts_{n}'];print('kts',n,c['matched'],c['missed_gt'],c['candidates_s'])
    for n,c in result['conservative_expansion'].items():
        print('conservative',n,c['matched'],c['missed_gt'],c['candidates_s'])
    for n,c in result['state_only'].items():
        print('state only',n,c['matched'],c['missed_gt'],c['candidates_s'])


if __name__=='__main__':main()
