"""Inspect saved density-balanced choices against the preceding fusion run."""
import csv
import gzip
import json
from pathlib import Path
import subprocess
from search import HERE,ROOT,sha,dump,table,match
from analyze_run import make_strip
from make_viewer import main as make_viewer


def csvrows(path):
    with path.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))


def main():
    parent=HERE/'runs/20261020_wave11_balanced_selection';out=parent/'inspection';out.mkdir(exist_ok=False)
    protocol=json.loads((parent/'protocol.json').read_text(encoding='utf-8'));items={i['id']:i for i in protocol['inputs']};rows=csvrows(parent/'crossfit_per_video_scores.csv')
    choices={(s['policy'],s['fold']):s for s in json.loads((parent/'selected_by_fold.json').read_text(encoding='utf-8'))};pred={}
    with gzip.open(parent/'predictions.jsonl.gz','rt',encoding='utf-8') as f:
        for line in f:
            r=json.loads(line);pred[(r['policy'],r['video_id'])]=r['times_s']
    converted=[]
    with gzip.open(out/'predictions.jsonl.gz','wt',encoding='utf-8',newline='\n') as f:
        for policy,objective in [('density_macro_f1','boundary_f1'),('interval_iou','interval_iou')]:
            for row in rows:
                if row['policy']!=policy:continue
                choice=choices[(policy,int(float(row['fold'])))];ident=choice['origin_run']+'/'+choice['origin_config_id']
                converted.append(dict(objective=objective,config_id=ident,**{k:v for k,v in row.items() if k not in ['policy','density_bucket']}))
                f.write(json.dumps(dict(config_id=ident,video_id=row['video_id'],times_s=pred[(policy,row['video_id'])]),separators=(',',':'))+'\n')
    table(out/'crossfit_per_video_scores.csv',converted);dump(out/'protocol.json',dict(**protocol,inspection_policy='boundary_f1 lane uses density_macro_f1 training selection; interval_iou lane uses interval_iou training selection. Standard evaluation metrics unchanged.'))
    make_viewer(out)
    checked=subprocess.check_output(['node',str(HERE/'verify_viewer.cjs'),str(out/'timeline_viewer.html')],text=True,cwd=ROOT);dump(out/'viewer_validation.json',json.loads(checked))
    old=HERE/'runs/20261020_wave6_state_activity_fusion';oldrows={r['video_id']:r for r in csvrows(old/'crossfit_per_video_scores.csv') if r['objective']=='boundary_f1'};oldpred={}
    wanted={(r['config_id'],v) for v,r in oldrows.items()}
    with gzip.open(old/'predictions.jsonl.gz','rt',encoding='utf-8') as f:
        for line in f:
            r=json.loads(line)
            if (r['config_id'],r['video_id']) in wanted:oldpred[r['video_id']]=r['times_s']
    now={r['video_id']:r for r in rows if r['policy']=='density_macro_f1'}
    density=lambda v:len(items[v]['boundaries'])/(items[v]['duration_s']/60)
    delta=lambda v:float(now[v]['f1'])-float(oldrows[v]['f1'])
    dense=[v for v in items if density(v)>=4];sparse=[v for v in items if density(v)<2]
    selected=[('dense_largest_f1_gain',max(dense,key=delta)),('dense_largest_f1_loss',min(dense,key=delta)),('sparse_largest_f1_loss',min(sparse,key=delta))]
    (out/'images').mkdir();cases=[]
    for rule,vid in selected:
        item=items[vid];refs=[b['time_s'] for b in item['boundaries']];before=oldpred[vid];after=pred[('density_macro_f1',vid)]
        a,_=match(before,refs,1);b,_=match(after,refs,1);oldhit={r for r,c in a};newhit={r for r,c in b}
        changed=sorted(newhit-oldhit) if 'gain' in rule else sorted(oldhit-newhit)
        if not changed:changed=[j for j in range(len(refs)) if j not in newhit] or [0]
        j=changed[len(changed)//2];boundary=item['boundaries'][j];path=out/'images'/(rule+'_'+vid+'.jpg')
        assert sha(ROOT/item['video'])==item['video_sha256'];make_strip(ROOT/item['video'],refs[j],path,boundary['raw_label'])
        cases.append(dict(rule=rule,video_id=vid,reference_time_s=refs[j],label=boundary['raw_label'],before_f1=float(oldrows[vid]['f1']),after_f1=float(now[vid]['f1']),
                          before_matched=j in oldhit,after_matched=j in newhit,before_nearby_s=[t for t in before if abs(t-refs[j])<=10],after_nearby_s=[t for t in after if abs(t-refs[j])<=10],
                          image=path.relative_to(out).as_posix(),image_sha256=sha(path),status='sampled_not_human_reviewed'))
    dump(out/'visual_cases.json',cases);dump(out/'inspection_receipt.json',dict(source_sha256=sha(Path(__file__)),videos=len(items),saved_predictions=len(converted),original_video_hashes_checked=True,selection='Declared largest gain/loss cases, not a representative random sample',paid_calls=0,model_calls=0))
    print(json.dumps(cases,ensure_ascii=False),flush=True)


if __name__=='__main__':main()
