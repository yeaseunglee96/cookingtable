"""Freeze all 17FN/72FP and sample original, hash-verified video contexts."""
import csv
import hashlib
import json
import math
import pathlib
import textwrap
import time
import cv2
import numpy as np
import networkx as nx
from PIL import Image,ImageDraw,ImageFont
from scipy.optimize import linear_sum_assignment

HERE=pathlib.Path(__file__).resolve().parent
ROOT=HERE.parents[2]
BASE=ROOT/'experiments/boundary_detection/20261021_S15P31E109-116_gemma_fixed_split/runs/fixed_v1'


def sha(p):return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()
def read(p):return json.loads(pathlib.Path(p).read_text(encoding='utf-8-sig'))
def dump(p,x):pathlib.Path(p).write_text(json.dumps(x,ensure_ascii=False,indent=2),encoding='utf-8')


def max_tp(pred,gt):
    graph=nx.Graph();graph.add_edges_from((('p',j),('g',k)) for j,t in enumerate(pred) for k,b in enumerate(gt) if abs(t-b)<=1+1e-9)
    return len(nx.max_weight_matching(graph,maxcardinality=True))


def can_match_pred(j,pred,gt,target):
    return any(1+max_tp([t for n,t in enumerate(pred) if n!=j],[b for n,b in enumerate(gt) if n!=k])==target for k,b in enumerate(gt) if abs(pred[j]-b)<=1+1e-9)


def can_match_gt(k,pred,gt,target):
    return any(1+max_tp([t for n,t in enumerate(pred) if n!=j],[b for n,b in enumerate(gt) if n!=k])==target for j,t in enumerate(pred) if abs(t-gt[k])<=1+1e-9)


def main():
    out=HERE/'runs/baseline_audit';out.mkdir(parents=True,exist_ok=False);images=out/'images';images.mkdir();individual=out/'individual';individual.mkdir()
    protocol=read(BASE/'protocol.json');videos=read(BASE/'split_manifest.json')['test'];preds=read(BASE/'predictions.json');allcases=[];totals=[0,0,0];inputs=[]
    with np.load(BASE/'test_scores.npz') as z:score={v['id']:z['gemma_5seed__'+v['id']].copy() for v in videos}
    for v in videos:
        vid=v['id'];gtref=list(csv.DictReader((ROOT/v['csv_path']).open(encoding='utf-8-sig',newline='')));gt=[round(float(s['start_s']),3) for s in gtref[1:]]
        pred=next(r['times'] for r in preds if r['method']=='gemma_5seed' and r['video_id']==vid and r['rate']==4)
        distance=np.abs(np.asarray(pred)[:,None]-np.asarray(gt)[None,:]);cost=np.where(distance<=1+1e-9,distance/2/(max(distance.shape)+1),1.)
        a,b=linear_sum_assignment(cost);pairs=[(int(j),int(k)) for j,k in zip(a,b) if distance[j,k]<=1+1e-9];tp=len(pairs);assert tp==max_tp(pred,gt)
        totals=[x+y for x,y in zip(totals,[tp,len(pred)-tp,len(gt)-tp])]
        matchedp={j for j,k in pairs};matchedg={k for j,k in pairs}
        s=score[vid];ts=np.arange(len(s),dtype=float);valid=np.arange(1,len(ts)-1);peaks=valid[(s[valid]>=s[valid-1])&(s[valid]>s[valid+1])];key=lambda j:(-float(s[j]),int(j));order=list(dict.fromkeys(sorted(peaks,key=key)+sorted(valid,key=key)));rank={int(j):n+1 for n,j in enumerate(order)}
        review=read(ROOT/v['review_path']);segments=[s for x in review['videos'] if x['sha256'].removeprefix('sha256:')==v['oid'] for s in x['annotation']['segments']]
        for row in gtref:
            assert any(x.get('reviewed') is True and round(x['start_s'],3)==float(row['start_s']) and round(x['end_s'],3)==float(row['end_s']) and x['label']==row['label'] for x in segments)
        objectpath=ROOT/'.git/lfs/objects'/v['oid'][:2]/v['oid'][2:4]/v['oid'];assert objectpath.is_file() and sha(objectpath)==v['oid']
        for kind,indices in [('FN',[k for k in range(len(gt)) if k not in matchedg]),('FP',[j for j in range(len(pred)) if j not in matchedp])]:
            for j in indices:
                t=gt[j] if kind=='FN' else pred[j];active=[r for r in gtref if float(r['start_s'])<=t<float(r['end_s'])];label=gtref[j+1]['label'] if kind=='FN' else (active[0]['label'] if active else 'outside annotation')
                nearpred=sorted(pred,key=lambda x:abs(x-t))[:4];neargt=sorted(gt,key=lambda x:abs(x-t))[:4];nearidx=np.flatnonzero(abs(ts-t)<=1+1e-9)
                allcases.append(dict(kind=kind,video_id=vid,oid=v['oid'],time_s=t,label=label,active_reference=active,nearest_predictions=nearpred,nearest_references=neargt,
                                     assignment_ambiguous=can_match_gt(j,pred,gt,tp) if kind=='FN' else can_match_pred(j,pred,gt,tp),
                                     score_window=[dict(time_s=float(ts[k]),score=float(s[k]),candidate_rank=rank.get(int(k)),is_local_peak=bool(k in peaks)) for k in np.flatnonzero(abs(ts-t)<=4)],
                                     best_score_within1s=float(s[nearidx].max()) if len(nearidx) else None,
                                     sample_rank=int(rank.get(int(round(t)),0)),reference_path=v['csv_path'],review_path=v['review_path'],source_path=v['video_path'],lfs_object=objectpath.relative_to(ROOT).as_posix()))
        inputs.append(dict(**v,original_sha256=sha(objectpath),csv_sha256=sha(ROOT/v['csv_path']),review_sha256=sha(ROOT/v['review_path']),chosen_pairs=[dict(prediction_s=pred[j],reference_s=gt[k],error_s=pred[j]-gt[k]) for j,k in pairs],candidate_count=len(pred),gt_boundaries=gt))
    assert totals==[29,72,17],totals
    allcases.sort(key=lambda x:(0 if x['kind']=='FN' else 1,x['video_id'],x['time_s']))
    counts={'FN':0,'FP':0}
    for case in allcases:counts[case['kind']]+=1;case['case_id']=case['kind']+str(counts[case['kind']]).zfill(2)
    dump(out/'cases.json',allcases);dump(out/'input_receipt.json',dict(status='frozen_before_frame_review',baseline_protocol_sha256=sha(BASE/'protocol.json'),baseline_predictions_sha256=sha(BASE/'predictions.json'),baseline_scores_sha256=sha(BASE/'test_scores.npz'),source_sha256=sha(__file__),counts=counts,totals=totals,inputs=inputs,
                                                  matching='Hungarian max cardinality/minimum timing error; separate graph cardinality and per-error possible alternative assignment checks',frame_scope='sampled nominal OpenCV seeks from verified originals; not full-video review or independently validated exact decoder PTS'))
    fontpath=ROOT/'experiments/boundary_detection/20261020_S15P31E109-105_s1_cross_benchmark/validation/PretendardVariable.ttf';font=ImageFont.truetype(str(fontpath),16);small=ImageFont.truetype(str(fontpath),14);bold=ImageFont.truetype(str(fontpath),19)
    width,tileh,rowh=224,126,190;offsets=[-2,-1,-.5,0,.5,1,2];pages=[];captures={};frame_receipts=[]
    for number,case in enumerate(allcases):
        oid=case['oid'];obj=ROOT/case['lfs_object']
        if oid not in captures:captures[oid]=cv2.VideoCapture(str(obj));assert captures[oid].isOpened()
        cap=captures[oid];duration=next(v['duration_s'] for v in videos if v['id']==case['video_id']);sheet=Image.new('RGB',(7*width,rowh),'white');draw=ImageDraw.Draw(sheet)
        title=f"{case['case_id']} {case['video_id']} {case['kind']} @{case['time_s']:.3f}s | {case['label']}"
        draw.text((6,3),title,font=font,fill='#a52929' if case['kind']=='FN' else '#7c4c08');draw.text((6,24),f"nearest GT {case['nearest_references'][:2]} / predictions {case['nearest_predictions'][:2]} / alternative assignment={case['assignment_ambiguous']}",font=small,fill='#333333')
        for col,offset in enumerate(offsets):
            target=max(0,min(duration-.06,case['time_s']+offset));cap.set(cv2.CAP_PROP_POS_MSEC,target*1000);ok,frame=cap.read();assert ok,(case['case_id'],target)
            reported=cap.get(cv2.CAP_PROP_POS_MSEC)/1000;rgb=cv2.cvtColor(frame,cv2.COLOR_BGR2RGB);im=Image.fromarray(rgb);im.thumbnail((width-4,tileh));x=col*width+(width-im.width)//2;y=49+(tileh-im.height)//2;sheet.paste(im,(x,y));draw.text((col*width+4,177),f'{target:.3f}s ({offset:+g})',font=small,fill='black')
            frame_receipts.append(dict(case_id=case['case_id'],nominal_target_s=target,opencv_reported_s=reported,decoded_rgb_sha256=hashlib.sha256(rgb.tobytes()).hexdigest(),shape=list(rgb.shape)))
        file=individual/(case['case_id']+'.jpg');sheet.save(file,quality=92);case['image']=file.relative_to(out).as_posix();case['image_sha256']=sha(file)
        page=number//8
        if page>=len(pages):pages.append(Image.new('RGB',(width*7,rowh*8+34),'#e5e7eb'))
        pages[page].paste(sheet,(0,34+(number%8)*rowh))
        print(case['case_id'],flush=True)
    for cap in captures.values():cap.release()
    for j,page in enumerate(pages):
        draw=ImageDraw.Draw(page);draw.text((8,6),f'Baseline error audit page {j+1}/{len(pages)} | sampled originals, not human reannotation',font=bold,fill='black');page.save(images/f'page_{j+1:02d}.jpg',quality=94)
    dump(out/'cases.json',allcases);dump(out/'frame_receipts.json',frame_receipts);dump(out/'frame_preparation.json',dict(status='all89_context_sheets_prepared_not_yet_reviewed',case_count=len(allcases),decoded_frames=len(frame_receipts),pages=len(pages),font_sha256=sha(fontpath),individual_hashes={c['case_id']:c['image_sha256'] for c in allcases},page_hashes={p.name:sha(p) for p in images.glob('*.jpg')}))


if __name__=='__main__':main()
