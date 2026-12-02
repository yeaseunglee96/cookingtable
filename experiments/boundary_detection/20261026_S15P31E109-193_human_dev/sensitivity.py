"""Apply the already-declared reference-text sensitivity to fixed followup outputs."""
import importlib.util
from pathlib import Path
import numpy as np

H=Path(__file__).resolve().parent;R=H.parents[2]
s=importlib.util.spec_from_file_location('sensitivity_human',H/'evaluate.py')
h=importlib.util.module_from_spec(s);s.loader.exec_module(h)
p=h.p


def main():
    parent=H/'runs/frozen_v3';out=H/'runs/frozen_followup_v1'
    assert (out/'completion.json').exists()
    target=out/'label_change_only_sensitivity.json';assert not target.exists()
    manifest=p.read(parent/'protocol.json')['manifest_rows'];items=[]
    for row in manifest:
        meta,changed=h.annotations(row)
        bounds=[t for t in changed if t in p.am.eligible_boundaries(meta)]
        meta=dict(meta,boundary_times_s=bounds)
        with np.load(parent/'features'/f"{row['video_id']}.npz") as z:
            items.append({'id':row['video_id'],'duration':float(row['duration_s']),'times':z['timestamps_s'].copy(),
                          'mask':z['evaluation_mask'].copy(),'meta':meta,'bounds':bounds})
    protocol=p.read(out/'protocol.json');result={}
    for name in ['original_balance','soft150']:
        selection=protocol['methods'][name]['selection']['selection']
        with np.load(out/f'{name}_scores.npz') as z:scores={i['id']:z[i['id']].copy() for i in items}
        result[name]=p.metric(items,scores,selection['threshold'],selection['nms_s'])
    original=p.ev.peaks
    try:
        p.ev.peaks=lambda times,scores,valid,threshold,nms_s:[float(times[k]) for k in range(1,len(times)-1) if valid[k] and scores[k]>=threshold]
        raw=p.read(out/'raw_global_cuts.json');scores={}
        for i in items:
            values=np.full(len(i['times']),-1.,np.float32)
            indexes=np.searchsorted(i['times'],raw[i['id']]);assert np.array_equal(i['times'][indexes],raw[i['id']])
            values[indexes]=1.;scores[i['id']]=values
        result['global_segments']=p.metric(items,scores,.5,0.)
    finally:p.ev.peaks=original
    p.dump(target,{'at':p.now(),'scope':'same predeclared text-change-only reference sensitivity; fixed predictions; not primary replacement',
                   'source_sha256':p.sha(__file__),'results':result})
    print('Human followup reference sensitivity saved')


if __name__=='__main__':main()
