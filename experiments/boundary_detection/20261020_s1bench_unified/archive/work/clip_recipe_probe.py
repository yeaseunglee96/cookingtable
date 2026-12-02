"""Caption-free lightweight vision-language probe for the recipe-guided hypothesis.

Uses cached CLIP image embeddings from kts_experiment.py. No target timestamps are
used in candidate selection; they are read only in the evaluation section.
"""
import json
import time
from pathlib import Path

import numpy as np
import torch
from scipy.ndimage import gaussian_filter1d
from transformers import CLIPModel, CLIPTokenizerFast

ROOT = Path(__file__).parent
MODEL = 'openai/clip-vit-base-patch32'
SECONDS = np.arange(3, 134)
GT = [14, 24, 39, 46, 52, 57, 70, 78, 83, 88, 104]

DISHES = {
    'steak': 'a top-down photo of a cooked beef steak in a frying pan',
    'fried_rice': 'a top-down photo of fried rice in a frying pan',
    'ramen': 'a top-down photo of ramen noodles in a cooking pot',
    'pancake': 'a top-down photo of a pancake in a frying pan',
    'omelette': 'a top-down photo of an omelette in a frying pan',
    'grilled_chicken': 'a top-down photo of grilled chicken breast in a frying pan',
    'salmon': 'a top-down photo of grilled salmon in a frying pan',
    'vegetables': 'a top-down photo of stir-fried vegetables in a frying pan',
}

# Generic visual stages for a pan-steak recipe. These contain no video times.
STAGES = {
    'empty_open_pan': 'a top-down photo of an empty open frying pan',
    'oil_poured': 'a top-down photo of a hand pouring oil into a frying pan',
    'raw_meat_added': 'a top-down photo of raw steak in an open frying pan',
    'seasoning_added': 'a top-down photo of a hand sprinkling seasoning over steak',
    'closed_pan': 'a top-down photo of a closed black double-sided frying pan',
    'browned_meat_visible': 'a top-down photo of browned cooked steak in an open frying pan',
    'steak_cutting': 'a top-down photo of a hand cutting cooked steak with a knife',
}

def text_features(model, tokenizer, labels):
    tokens=tokenizer(list(labels.values()),padding=True,truncation=True,return_tensors='pt')
    with torch.inference_mode():
        f=model.get_text_features(**tokens)
        if hasattr(f,'pooler_output'):
            f=f.pooler_output
        f=torch.nn.functional.normalize(f,dim=-1)
    return f.cpu().numpy().astype(np.float64)

def match(pred,tol=3):
    edges=sorted((abs(p-g),g,p) for p in pred for g in GT if abs(p-g)<=tol)
    used_g,used_p,matches=set(),set(),[]
    for err,g,p in edges:
        if g not in used_g and p not in used_p:
            used_g.add(g);used_p.add(p);matches.append({'gt':g,'candidate':p,'error_s':err})
    return {'matched':len(matches),'total_gt':len(GT),'recall':len(matches)/len(GT),
            'median_error_s':float(np.median([v['error_s'] for v in matches])) if matches else None,
            'missed_gt':sorted(set(GT)-used_g),'matches':sorted(matches,key=lambda x:x['gt'])}

def select_peaks(score,n,min_gap=3):
    # A fixed, label-free policy: strongest semantic-score changes first.
    order=np.argsort(score)[::-1]
    chosen=[]
    for i in order:
        t=int(SECONDS[i])
        if t < 5 or t > 131:
            continue
        if all(abs(t-x)>=min_gap for x in chosen):
            chosen.append(t)
        if len(chosen)==n:
            break
    return sorted(chosen)

def main():
    start=time.perf_counter()
    image=np.load(ROOT/'clip_masked_1fps.npy').astype(np.float64)
    assert image.shape[0]==len(SECONDS)
    model=CLIPModel.from_pretrained(MODEL,local_files_only=True).eval()
    tokenizer=CLIPTokenizerFast.from_pretrained(MODEL,local_files_only=True)
    dish_text=text_features(model,tokenizer,DISHES)
    stage_text=text_features(model,tokenizer,STAGES)
    # Only completed-food frames, well inside the cooking section. Selection is
    # determined by the last 20 seconds of cooking footage, not ground truth.
    final_idx=np.where((SECONDS>=114)&(SECONDS<=133))[0]
    dish_by_frame=image[final_idx] @ dish_text.T
    dish_sim=dish_by_frame.mean(axis=0)
    dish_prob=torch.softmax(torch.tensor(dish_sim*100),dim=0).numpy()
    ranked=sorted([{'dish':k,'similarity':float(dish_sim[j]),'softmax_within_options':float(dish_prob[j])}
                   for j,k in enumerate(DISHES)],key=lambda x:-x['similarity'])

    semantic=image @ stage_text.T
    smooth=gaussian_filter1d(semantic,sigma=1,axis=0)
    # Semantic change at t compares score vector around t; each text dimension
    # is centered and scaled before taking Euclidean distance.
    centered=smooth-smooth.mean(axis=0,keepdims=True)
    scaled=centered/(centered.std(axis=0,keepdims=True)+1e-6)
    change=np.zeros(len(SECONDS))
    change[1:-1]=np.linalg.norm(scaled[2:]-scaled[:-2],axis=1)
    result={'video':'U84grB8u_-k.mp4','model':MODEL,'vision_input':'same 3..133 s caption-excluded crop as KTS',
            'dish_rank_last_20s':ranked,
            'dish_frame_top1_counts_last_20s':{k:int(np.sum(np.argmax(dish_by_frame,axis=1)==j)) for j,k in enumerate(DISHES)},
            'stage_prompts':STAGES,'method':'CLIP text-stage score-vector change; sigma=1 s; nonmax gap 3 s',
            'candidate_selection_uses_gt':False,'runtime_s':None,'conditions':{},
            'stage_similarity_at_seconds':{str(t):{k:round(float(semantic[t-3,j]),4) for j,k in enumerate(STAGES)}
                                           for t in [15,40,50,60,75,90,110,120]}}
    for n in (12,20):
        pred=select_peaks(change,n)
        result['conditions'][f'clip_recipe_{n}']={'candidates_s':pred,**match(pred)}
    result['runtime_s']=round(time.perf_counter()-start,2)
    (ROOT/'clip_recipe_results.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'dish_rank':ranked[:4],'conditions':{k:{'candidates_s':v['candidates_s'],
          'matched':v['matched'],'missed_gt':v['missed_gt']} for k,v in result['conditions'].items()},
          'runtime_s':result['runtime_s']},ensure_ascii=False,indent=2))

if __name__=='__main__': main()
