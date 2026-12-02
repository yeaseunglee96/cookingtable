"""Small signal-level checks for the adapted parser, not a video benchmark."""
import numpy as np
import paper_phase as p

rows=[];e=np.zeros((64,2),np.float32);e[:,0]=1
for w in (2,4,8):
    valid=np.ones(64,bool);valid[:w]=False;valid[-w:]=False
    score=p.novelty_gpu(e,w);ix,_=p.recursive(score,valid,w,.005)
    assert ix==[],ix
    change=e.copy();change[32:]=[0,1]
    score=p.novelty_gpu(change,w);ix,_=p.recursive(score,valid,w,.005)
    assert len(ix)==1 and abs(ix[0]-32)<=1,ix
    rows.append({'width':w,'constant_predictions':[],'jump_predictions':ix})
p.core.dump(p.core.H/'synthetic_rtp_verification.json',{'status':'PASS','source_sha256':p.core.sha(__file__),
    'scope':'constant embedding produces0; single orthogonal step produces1 within1sample; widths2/4/8; not fresh video validation','records':rows})
print(rows)
