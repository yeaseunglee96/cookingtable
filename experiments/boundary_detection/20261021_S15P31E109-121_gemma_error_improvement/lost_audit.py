"""Audit old true positives lost by stage decoder, including every postprocessing gate."""
import csv,collections,hashlib
import numpy as np
import cv2
import networkx as nx
from scipy.ndimage import gaussian_filter1d
from scipy.optimize import linear_sum_assignment
from PIL import Image,ImageDraw,ImageFont
from cache_scores import HERE,ROOT,OLD,core,fixed

def matching(pred,gt):
    d=abs(np.asarray(pred)[:,None]-gt[None,:]);a,b=linear_sum_assignment(np.where(d<=1+1e-9,d/2/(max(d.shape)+1),1));return [(int(j),int(k)) for j,k in zip(a,b) if d[j,k]<=1+1e-9]

def possible(k,pred,gt,tp):
    for j,t in enumerate(pred):
        if abs(t-gt[k])>1+1e-9:continue
        g=nx.Graph();g.add_edges_from((('p',a),('g',b)) for a,p in enumerate(pred) if a!=j for b,v in enumerate(gt) if b!=k and abs(p-v)<=1+1e-9)
        if len(nx.max_weight_matching(g,maxcardinality=True))+1==tp:return True
    return False

def main():
    out=HERE/'runs/lost_audit_v1';out.mkdir(parents=True,exist_ok=False);(out/'images').mkdir()
    _,split,receipts,audit=fixed.inputs(core.read(OLD/'config.yaml'));refs={r['id']:r for r in receipts}
    oldpred=core.read(HERE/'runs/decode_v1/baseline_test_predictions.json');newpred=core.read(HERE/'runs/stage_decode_v2/stage_test_predictions.json')
    z=np.load(HERE/'runs/stage_decode_v2/stage_scores.npz');oz=np.load(HERE/'runs/score_preparation/scores.npz');cases=[];lost=[];gained=[];shared=[]
    for i in split['test']:
        vid=i['id'];op=next(r['times'] for r in oldpred if r['video_id']==vid);npred=next(r['times'] for r in newpred if r['video_id']==vid)
        old=matching(op,i['bounds']);new=matching(npred,i['bounds']);om={k:j for j,k in old};nm={k:j for j,k in new}
        lost.extend((vid,float(i['bounds'][k])) for k in om if k not in nm);gained.extend((vid,float(i['bounds'][k])) for k in nm if k not in om);shared.extend((vid,float(i['bounds'][k])) for k in om if k in nm)
        score=z['score__'+vid];pair=z['pair__'+vid];primary=gaussian_filter1d(score,.5);combined=gaussian_filter1d(.75*score+.25*pair,.5)
        active=np.arange(1,len(score)-1);active=active[combined[active]>=.4];groups=np.split(active,np.flatnonzero(np.diff(active)>1)+1);edges=np.unique([j for g in groups if len(g) for j in [g[0],g[-1]]]).astype(int)
        rows=list(csv.DictReader((ROOT/refs[vid]['csv_path']).open(encoding='utf-8-sig',newline='')))
        for k,j in om.items():
            if k in nm:continue
            t=float(i['bounds'][k]);near=abs(i['times']-t)<=1+1e-9;eligible=active[near[active]];nearedges=edges[near[edges]];nearcut=[p for p in npred if abs(p-t)<=1+1e-9]
            if nearcut:reason='assignment_competition'
            elif not len(eligible):reason='pair_fusion_below_threshold' if primary[near].max()>=.4 else 'boundary_score_below_threshold'
            elif not len(nearedges):reason='episode_interior_removed'
            else:reason='spacing3_suppression'
            receipt=refs[vid];oid=receipt['oid'];source=ROOT/'.git/lfs/objects'/oid[:2]/oid[2:4]/oid;assert core.sha(source)==oid
            cases.append(dict(case_id=f'L{len(cases)+1:02d}',video_id=vid,oid=oid,time_s=t,label=rows[k+1]['label'],reference_path=receipt['csv_path'],review_path=receipt['review_path'],lfs_object=str(source),
                old_prediction_s=op[j],nearest_new_predictions=sorted(npred,key=lambda p:abs(p-t))[:4],reason=reason,new_assignment_ambiguous=possible(k,npred,i['bounds'],len(new)),
                old_assignment_ambiguous=possible(k,op,i['bounds'],len(old)),raw_primary_max_within1s=float(score[near].max()),smooth_primary_max_within1s=float(primary[near].max()),combined_max_within1s=float(combined[near].max()),
                score_window=[dict(t=float(i['times'][q]),old=float(oz['mean__'+vid][q]),new=float(score[q]),pair=float(pair[q]),combined=float(combined[q]),active=bool(q in active),episode_edge=bool(q in edges),output=bool(i['times'][q] in npred)) for q in np.flatnonzero(abs(i['times']-t)<=4)]))
    assert len(shared)+len(lost)==29 and len(shared)+len(gained)==23
    font=ImageFont.truetype(str(HERE.parent/'20261020_S15P31E109-105_s1_cross_benchmark/validation/PretendardVariable.ttf'),16);small=ImageFont.truetype(str(HERE.parent/'20261020_S15P31E109-105_s1_cross_benchmark/validation/PretendardVariable.ttf'),13)
    pages=[];frame_receipts=[]
    for n,c in enumerate(cases):
        cap=cv2.VideoCapture(c['lfs_object']);assert cap.isOpened();sheet=Image.new('RGB',(1568,196),'white');d=ImageDraw.Draw(sheet)
        d.text((5,3),f"{c['case_id']} {c['video_id']} @{c['time_s']:.3f}s | {c['label']}",font=font,fill='black');d.text((5,25),f"{c['reason']} | old={c['old_prediction_s']} / new nearest={c['nearest_new_predictions'][:2]}",font=small,fill='#993333')
        for col,offset in enumerate([-2,-1,-.5,0,.5,1,2]):
            target=max(0,c['time_s']+offset);cap.set(cv2.CAP_PROP_POS_MSEC,target*1000);ok,frame=cap.read();assert ok
            rgb=cv2.cvtColor(frame,cv2.COLOR_BGR2RGB);im=Image.fromarray(rgb);im.thumbnail((220,128));sheet.paste(im,(col*224+(224-im.width)//2,47+(128-im.height)//2));d.text((col*224+4,179),f'{target:.3f}s',font=small,fill='black')
            frame_receipts.append(dict(case_id=c['case_id'],target_s=target,reported_s=cap.get(cv2.CAP_PROP_POS_MSEC)/1000,rgb_sha256=hashlib.sha256(rgb.tobytes()).hexdigest()))
        cap.release();p=out/'images'/f"{c['case_id']}.jpg";sheet.save(p,quality=94);c['image']=str(p);c['image_sha256']=core.sha(p)
        page=n//6
        if len(pages)<=page:pages.append(Image.new('RGB',(1568,196*6),'#ddd'))
        pages[page].paste(sheet,(0,(n%6)*196))
    for n,page in enumerate(pages):page.save(out/f'page_{n+1:02d}.jpg',quality=94)
    core.dump(out/'cases.json',cases);core.dump(out/'frames.json',frame_receipts)
    core.dump(out/'summary.json',dict(at=core.now(),old_tp=29,new_tp=23,shared=shared,lost=lost,gained=gained,reason_counts=dict(collections.Counter(c['reason'] for c in cases)),
        source_sha256=core.sha(__file__),status='prepared_before_visual_review',sampling='Original-video nominal OpenCV seeks; not full playback or independent PTS verification.'))
    print(__import__('json').dumps(dict(lost=lost,gained=gained,reasons=dict(collections.Counter(c['reason'] for c in cases)))),flush=True)

if __name__=='__main__':main()
