import json
def load(v,m):
    d=json.load(open(f'{v}_{m}.json')); return d
def key(r): return (r.get('verb'), str(r.get('object','')).lower().strip())
out={}
for v in ('portrait','landscape'):
    runs={m:load(v,m) for m in ('serial','2','4')}
    meta_chunks=None
    rows={m:{int(r['t']):r for r in runs[m]['rows']} for m in runs}
    n=runs['serial']['frames']; step=192
    res={}
    for a,b in (('serial','2'),('serial','4'),('2','4')):
        per=[]
        for p in range(0,n,step):
            ts=[t for t in range(p,min(n,p+step)) if t in rows[a] and t in rows[b]]
            vo=sum(key(rows[a][t])==key(rows[b][t]) for t in ts)/len(ts); vb=sum(rows[a][t].get('verb')==rows[b][t].get('verb') for t in ts)/len(ts)
            per.append([round(vo,3),round(vb,3)])
        res[a+'_vs_'+b]=per
    # object vocab examples where verb same but object differs, piece 0 serial vs 2
    ex=[]
    for t in range(0,192,20):
        if t in rows['serial'] and t in rows['2']: ex.append([t,key(rows['serial'][t]),key(rows['2'][t])])
    res['examples_piece0']=ex[:8]
    out[v]=res
m=chr(35)*3;print(m+json.dumps(out,ensure_ascii=False)+m)
