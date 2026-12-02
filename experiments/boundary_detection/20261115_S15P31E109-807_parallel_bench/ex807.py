import json,collections
def rows(v,m): return {int(r['t']):r for r in json.load(open(f'{v}_{m}.json'))['rows']}
out={}
for v in ('portrait','landscape'):
    s,p=rows(v,'serial'),rows(v,'2')
    ex=[[t,s[t].get('verb'),s[t].get('object'),p[t].get('verb'),p[t].get('object')] for t in range(200,1301,90) if t in s and t in p]
    cs=collections.Counter(str(r.get('object','')).lower() for t,r in s.items() if t>=192).most_common(8)
    cp=collections.Counter(str(r.get('object','')).lower() for t,r in p.items() if t>=192).most_common(8)
    out[v]={'ex':ex,'serial_objects':cs,'parallel_objects':cp}
m=chr(35)*3;print(m+json.dumps(out,ensure_ascii=False)+m)
