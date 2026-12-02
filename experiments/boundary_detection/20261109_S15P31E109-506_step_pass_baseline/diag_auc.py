import json,sys,pathlib,collections
import numpy as np
E=pathlib.Path(sys.argv[1]); R=pathlib.Path(sys.argv[2]); ST={s["sid"]:s for s in json.loads((E/"steps72.json").read_text(encoding="utf-8"))}; Q={q["q"]:q for q in json.loads((E/"pod/queries.json").read_text(encoding="utf-8"))}
out={}
for n in sys.argv[3:]:
    y=[];p=[]
    for l in (R/f"{n}.jsonl").read_text().splitlines():
        r=json.loads(l); q=Q[r["q"]]; s=ST[q["sid"]]
        if s["err"] or r["p"] is None: continue
        y.append(q["t"]>=s["end"]); p.append(r["p"])
    y=np.array(y);p=np.array(p); o=p.argsort(); rk=np.empty(len(p)); rk[o]=np.arange(len(p))
    for v in np.unique(p):
        m=p==v; rk[m]=rk[m].mean()
    pos=y.sum(); neg=len(y)-pos; auc=(rk[y].sum()-pos*(pos-1)/2)/(pos*neg)
    bal=lambda t:(np.mean(p[y]>=t)+np.mean(p[~y]<t))/2
    best=max(np.arange(.02,1,.02),key=bal)
    out[n]=dict(queries=len(y),pos_share=round(float(y.mean()),3),auroc=round(float(auc),4),best_balanced_acc=round(float(bal(best)),4),at_th=round(float(best),2),p_mean_pos=round(float(p[y].mean()),3),p_mean_neg=round(float(p[~y].mean()),3))
    print(n,out[n])
(E/"runs/judge_auc.json").write_text(json.dumps(out,indent=1))
