"""S15P31E109-399 H: 120초 이후 창 클립 단위 짝지은 부트스트랩(2000회, seed 20261103). 실행: python post120_boot.py > runs/post120/bootstrap.txt"""
import json,random,sys
sys.path.insert(0,'.')
import post120 as P
plan=json.loads((P.SEL/"plan.json").read_text(encoding="utf-8"))
man={c["clip_sha256"][:12]:c for c in P.manifest()}
per={}
for f in ["full","S1m3_10","U_S1m3_10","HY4","U_HY4"]:
    per[f]=[]
    for w in plan:
        gt,segs,unk=P.window_truth(man[w["clip"]],w["start"],w["frames"]);n=w["frames"]
        sg=sorted(json.loads((P.HERE/"runs/post120"/w["window"]/f"480p_b64_{f}"/"segments.json").read_text(encoding="utf-8")),key=lambda s:float(s["start_s"]))
        pred=[float(s["start_s"]) for s in sg[1:] if 0<float(s["start_s"])<n and not P.masked(float(s["start_s"]),unk)]
        cm=P.count_match(pred,len(gt),n)
        per[f].append((len(P.match_boundaries(cm,gt,3)),len(cm),len(gt),len(P.match_boundaries(pred,gt,3))))
def F(rows):
    tp=sum(r[0] for r in rows);pc=sum(r[1] for r in rows);g=sum(r[2] for r in rows);return 2*tp/(pc+g)
def R(rows): return sum(r[3] for r in rows)/sum(r[2] for r in rows)
rng=random.Random(20261103);k=len(plan)
for a,b in [("S1m3_10","U_S1m3_10"),("HY4","U_HY4"),("HY4","full"),("S1m3_10","full")]:
    for nm,fn in [("F1cm",F),("recall",R)]:
        ds=[]
        for _ in range(2000):
            ix=[rng.randrange(k) for _ in range(k)]
            ds.append(fn([per[a][i] for i in ix])-fn([per[b][i] for i in ix]))
        ds.sort();print(a,"-",b,nm,round(fn(per[a])-fn(per[b]),3),"CI",round(ds[50],3),round(ds[1949],3))
