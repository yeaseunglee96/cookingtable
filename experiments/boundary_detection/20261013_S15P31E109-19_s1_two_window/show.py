import json,sys,pandas as pd
r=pd.DataFrame(json.load(open('results.json'))['rows'])
for tol in (2,5):
  g=r[(r.tol==tol)].groupby(['method','budget_pm'])[['tp','n_ref','n_cand_Z']].sum()
  g['recall']=g.tp/g.n_ref; g['precision']=g.tp/g.n_cand_Z
  t=g.reset_index().pivot_table(index='method',columns='budget_pm',values='recall')[[1,2,3,6,12]]
  t['P@3']=g.reset_index().query('budget_pm==3').set_index('method').precision
  print('tol',tol,'(micro recall over videos)'); print(t.round(3).sort_values(3,ascending=False).to_string())
