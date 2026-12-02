"""GT-assisted relaxed local relocation bound on frozen selected predictions."""
from datetime import datetime,timezone
import itertools
import math
from pathlib import Path
import subprocess
import json
import networkx as nx
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from search import HERE,ROOT,sha,dump,table
from compare_runs import read_run


def ordered_tp(truth,prediction,tolerance):
    truth=sorted(truth);prediction=sorted(prediction);i=j=found=0
    while i<len(truth) and j<len(prediction):
        if prediction[j]<truth[i]-tolerance-1e-9:j+=1
        elif prediction[j]>truth[i]+tolerance+1e-9:i+=1
        else:found+=1;i+=1;j+=1
    return found


def graph_tp(truth,prediction,tolerance):
    graph=nx.Graph();left=[('g',i) for i in range(len(truth))];right=[('p',j) for j in range(len(prediction))];graph.add_nodes_from(left,bipartite=0);graph.add_nodes_from(right,bipartite=1)
    for i,t in enumerate(truth):
        for j,p in enumerate(prediction):
            if abs(t-p)<=tolerance+1e-9:graph.add_edge(left[i],right[j])
    return len(nx.algorithms.bipartite.maximum_matching(graph,top_nodes=left))//2


def main():
    out=HERE/'diagnostics/20261020_frozen_relocation_bound_v1';out.mkdir(exist_ok=False)
    sources={'W42_joint75':'20261020_wave42_joint_profiles32/j','W41_content':'20261020_wave41_content_profiles32/a'};radii=[0,.5,1,2,4,9]
    protocol=dict(created_utc=datetime.now(timezone.utc).isoformat(),execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),execution_source_sha256=sha(Path(__file__)),sources=sources,maximum_relocation_s=radii,target_tolerance_s=1,target_micro_f1=.85,scope='Frozen selected predictions/counts only. A prediction movable by at most r can match at+/-1s only if its original position lies within1+r of that GT. Maximum matching at1+r is an optimistic bound,ignoring ordering,spacing,candidate and collision restrictions. GT diagnosis,not a deployable refiner,new detector or changed target.',new_model_forwards=0,paid_calls=0)
    dump(out/'protocol.json',protocol);rows=[];inputs={};first=None;folds=None;checked=0
    try:
        for name,run in sources.items():
            folder=HERE/'runs'/run;proto,items,scores,predictions=read_run(folder);assert json.loads((folder/'validation.json').read_text())['status']=='passed'
            fingerprints={vid:(item['video_sha256'],item['label_sha256']) for vid,item in items.items()}
            if first is None:first=fingerprints;folds=proto['fold_by_video']
            else:assert fingerprints==first and proto['fold_by_video']==folds
            assert all(sha(ROOT/i['label'])==i['label_sha256'] for i in items.values())
            inputs[name]={n:sha(folder/n) for n in ['protocol.json','selected_by_fold.json','crossfit_per_video_scores.csv','predictions.jsonl.gz']}
            for row in scores:
                if row['objective']!='boundary_f1':continue
                vid=row['video_id'];item=items[vid];truth=[b['time_s'] for b in item['boundaries']];pred=predictions[row['config_id'],vid];assert len(truth)==int(row['n_ref']) and len(pred)==int(row['n_pred'])
                density=len(truth)/(item['duration_s']/60);bucket='sparse' if density<2 else 'middle' if density<4 else 'dense';previous=-1
                for radius in radii:
                    tp=ordered_tp(truth,pred,1+radius);independent=graph_tp(truth,pred,1+radius);assert tp==independent and previous<=tp<=min(len(truth),len(pred));previous=tp;checked+=1
                    if radius==0:assert tp==int(row['tp'])
                    rows.append(dict(source=name,video_id=vid,source_group=item['source_group'],density_bucket=bucket,maximum_relocation_s=radius,matching_tolerance_for_bound_s=1+radius,relaxed_tp_upper=tp,predictions=len(pred),human_boundaries=len(truth),relaxed_f1_upper=2*tp/(len(pred)+len(truth)),relaxed_count_tp_upper=min(len(pred),len(truth))))
        table(out/'per_video.csv',rows);summary=[]
        for name,radius,bucket in itertools.product(sources,radii,['all','sparse','middle','dense']):
            selected=[r for r in rows if r['source']==name and r['maximum_relocation_s']==radius and (bucket=='all' or r['density_bucket']==bucket)];p=sum(r['predictions'] for r in selected);g=sum(r['human_boundaries'] for r in selected);tp=sum(r['relaxed_tp_upper'] for r in selected);ceiling=sum(r['relaxed_count_tp_upper'] for r in selected);required=math.ceil(.85*(p+g)/2-1e-12)
            summary.append(dict(source=name,maximum_relocation_s=radius,density_bucket=bucket,videos=len(selected),predictions=p,human_boundaries=g,relaxed_tp_upper=tp,relaxed_micro_f1_upper=2*tp/(p+g),relaxed_macro_f1_upper=sum(r['relaxed_f1_upper'] for r in selected)/len(selected),relaxed_count_tp_upper=ceiling,relaxed_count_f1_upper=2*ceiling/(p+g),tp_required_for85pct=required,remaining_tp_gap_to85pct=max(0,required-tp),relaxed_bound_permits85pct=tp>=required))
        assert checked==384 and len(rows)==384 and len(summary)==48;table(out/'summary.csv',summary)
        plt.rcParams.update({'svg.fonttype':'none','svg.hashsalt':'S15P31E109-90-relocation-bound','axes.spines.top':False,'axes.spines.right':False});fig,ax=plt.subplots(figsize=(9,5))
        for name in sources:
            s=[r for r in summary if r['source']==name and r['density_bucket']=='all'];ax.plot([r['maximum_relocation_s'] for r in s],[r['relaxed_micro_f1_upper'] for r in s],marker='o',label=name)
        ax.axhline(.85,color='gray',linestyle='--',label='85% target');ax.set(xlabel='Maximum permitted movement per frozen prediction (seconds)',ylabel='Optimistic F1 upper bound at+/-1s',ylim=(0,1),title='GT-assisted relaxed bound;not detector performance');ax.grid(alpha=.2);ax.legend();fig.tight_layout();fig.savefig(out/'bound.svg');fig.savefig(out/'bound.png',dpi=130);plt.close(fig)
        assert sha(Path(__file__))==protocol['execution_source_sha256']
        dump(out/'validation.json',dict(status='passed',sources=2,videos_per_source=32,ordered_and_networkx_matchings_checked=checked,original1s_counts_reproduced=True,per_video_rows=len(rows),summary_rows=len(summary),inputs=inputs,source_sha256=sha(Path(__file__)),protocol_sha256=sha(out/'protocol.json'),figure_sha256=sha(out/'bound.svg'),scope=protocol['scope'],new_model_forwards=0,paid_calls=0))
        print(json.dumps([r for r in summary if r['density_bucket']=='all']),flush=True)
    except Exception as error:
        dump(out/'failure.json',dict(status='failed_diagnostic_preserved',exception_type=type(error).__name__,message=str(error),checked_matchings=checked,new_model_forwards=0,paid_calls=0));raise


if __name__=='__main__':main()
