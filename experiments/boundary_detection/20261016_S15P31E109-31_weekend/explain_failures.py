"""Post-hoc failure ledger. References do not affect detector selection."""
import json,csv,collections
import numpy as np
import run
def main():
    out=run.HERE/'runs/20261016_initial';p=json.loads((out/'protocol.json').read_text(encoding='utf-8'))
    ledger=[]
    for v in p['inputs']:
        if v['split']!='evaluation':continue
        for method in ['uniform','hsv_full','lab_tw5','hsv_tw5','pmsc_full_w5','clip_tw5','dino_tw5']:
            file=out/'selections'/v['id']/f'{method}_0.5.json'
            if not file.exists():continue
            obj=json.loads(file.read_text(encoding='utf-8'));tt=np.array(obj['times_s'])
            for ref in v['boundaries']:
                t=ref['time_s'];left=tt[tt<t];right=tt[tt>=t];a=float(left[-1]) if len(left) else None;b=float(right[0]) if len(right) else None;gap=b-a if a is not None and b is not None else None
                observed=gap is not None and gap<=1.00001
                reason='observed' if observed else ('no_frame_on_one_side' if a is None or b is None else ('nearby_frame_but_pair_gap_too_wide' if np.min(np.abs(tt-t))<=2 else 'no_frame_within_2s'))
                ledger.append({'video_id':v['id'],'reference_type':v['reference_type'],'method':method,'budget_fps':.5,'reference_time_s':t,'incoming_label':ref['incoming_label'],'reference_category':ref['category'],'nearest_before_s':a,'nearest_after_s':b,'pair_gap_s':gap,'observed':observed,'diagnostic':reason})
    run.write_csv(out/'boundary_failure_ledger.csv',ledger)
    summary={}
    for row in ledger:summary.setdefault(row['method'],collections.Counter())[row['diagnostic']]+=1
    run.dump(out/'failure_summary.json',summary);print('Failure ledger saved; no semantic causes inferred')
if __name__=='__main__':main()
