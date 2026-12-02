"""Additional label-free segment diagnostics and exportable research figures."""
import argparse
from collections import defaultdict,Counter
import csv
import json
from pathlib import Path
import numpy as np
from scipy.optimize import linear_sum_assignment
from scipy.stats import spearmanr
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from run import dump, table, metrics, summary,match,norm


def read_csv(path):
    with path.open(encoding='utf-8-sig',newline='') as f:
        return list(csv.DictReader(f))


def correlation(x,y):
    value=float(spearmanr(x,y).statistic)
    return value if np.isfinite(value) else None


def analyze(out):
    protocol=json.loads((out/'protocol.json').read_text(encoding='utf-8'))
    predictions=json.loads((out/'predictions.json').read_text(encoding='utf-8'))
    segments=[]
    for item in protocol['inputs']:
        truth=np.array([[s['start_s'],s['end_s']] for s in item['segments']])
        duration=truth[:,1]-truth[:,0]
        for method, budgets in predictions[item['id']].items():
            for budget,cand in budgets.items():
                edges=np.array([0.]+sorted(cand)+[item['duration_s']])
                pred=np.c_[edges[:-1],edges[1:]]
                overlap=np.maximum(0,np.minimum(truth[:,None,1],pred[None,:,1])-np.maximum(truth[:,None,0],pred[None,:,0]))
                union=np.maximum(truth[:,None,1],pred[None,:,1])-np.minimum(truth[:,None,0],pred[None,:,0])
                iou=overlap/np.maximum(union,1e-12)
                rec=dict(video_id=item['id'],method=method,budget_per_minute=int(budget),gt_segments=len(truth),pred_segments=len(pred),
                         gt_mean_best_iou=float(iou.max(axis=1).mean()),gt_duration_weighted_best_iou=float(np.average(iou.max(axis=1),weights=duration)))
                for threshold in [.1,.25,.5]:
                    feasible=iou>=threshold
                    cost=np.ones((len(truth),len(pred)+len(truth)))
                    cost[:,:len(pred)]=np.where(feasible,(1-iou)/(len(truth)+1),2.)
                    rr,cc=linear_sum_assignment(cost)
                    tp=sum(c<len(pred) and feasible[r,c] for r,c in zip(rr,cc))
                    rec['tp_iou_'+str(threshold)]=int(tp)
                segments.append(rec)
    table(out/'unlabelled_segment_scores.csv',segments)
    grouped=defaultdict(list)
    for r in segments:grouped[(r['method'],r['budget_per_minute'])].append(r)
    segsummary=[]
    for (method,budget),rs in grouped.items():
        d=dict(method=method,budget_per_minute=budget,gt_mean_best_iou_macro_video=float(np.mean([r['gt_mean_best_iou'] for r in rs])),
               gt_duration_weighted_best_iou_macro_video=float(np.mean([r['gt_duration_weighted_best_iou'] for r in rs])))
        for t in [.1,.25,.5]:
            m=metrics(sum(r['tp_iou_'+str(t)] for r in rs),sum(r['pred_segments'] for r in rs),sum(r['gt_segments'] for r in rs))
            d['unlabelled_segment_f1_at_'+str(t)]=m['f1']
        segsummary.append(d)
    table(out/'unlabelled_segment_summary.csv',segsummary)
    label_count=Counter(norm(s['label']) for i in protocol['inputs'] for s in i['segments'])
    sensitivity=defaultdict(lambda:[0,0])
    for item in protocol['inputs']:
        refs=item['boundaries']
        for method,budgets in predictions[item['id']].items():
            cand=budgets['6']
            for tolerance in [.5,1,'adaptive']:
                tol=[r['adaptive_tol_s'] for r in refs] if tolerance=='adaptive' else tolerance
                pairs,_=match(cand,[r['time_s'] for r in refs],tol)
                hits={r for r,c in pairs}
                for j,ref in enumerate(refs):
                    freq='singleton' if label_count[ref['label']]==1 else 'few' if label_count[ref['label']]<5 else 'frequent'
                    duration='<=2s' if ref['duration_s']<=2 else '2-5s' if ref['duration_s']<=5 else '5-15s' if ref['duration_s']<=15 else '>15s'
                    for axis,value in [('frequency_stratum',freq),('duration_stratum',duration)]:
                        counts=sensitivity[(method,tolerance,axis,value)];counts[0]+=int(j in hits);counts[1]+=1
    table(out/'stratified_tolerance_sensitivity.csv',[dict(method=k[0],tolerance_s=k[1],axis=k[2],stratum=k[3],hits=v[0],boundaries=v[1],recall=v[0]/v[1]) for k,v in sensitivity.items()])
    aggregate=read_csv(out/'aggregate_scores.csv')
    primary=[r for r in aggregate if r['budget_per_minute']=='6' and r['tolerance_s']=='1']
    primary.sort(key=lambda r:-float(r['f1']))
    controls=read_csv(out/'same_count_controls.csv')
    strata=read_csv(out/'stratified_recall.csv')
    perclass=read_csv(out/'per_label_boundary_recall.csv')
    vids=read_csv(out/'video_distribution.csv')
    pervideo=read_csv(out/'per_video_scores.csv')
    density={r['video_id']:float(r['density_per_minute']) for r in vids}
    trends=[]
    for main in primary:
        cls=[r for r in perclass if r['method']==main['method']]
        pv=[r for r in pervideo if r['method']==main['method'] and r['budget_per_minute']=='6' and r['tolerance_s']=='1']
        trends.append(dict(method=main['method'],label_support_vs_recall_spearman=correlation([int(r['segments']) for r in cls],[float(r['recall']) for r in cls]),
                           video_density_vs_recall_spearman=correlation([density[r['video_id']] for r in pv],[float(r['recall']) for r in pv]),
                           video_density_vs_precision_spearman=correlation([density[r['video_id']] for r in pv],[float(r['precision']) for r in pv])))
    table(out/'exploratory_frequency_correlations.csv',trends)
    # Paired source-group resampling for differences to uniform, no individual-event IID assumption.
    paired=[]
    video_group={r['video_id']:r['source_group'] for r in vids}
    groups=sorted(set(video_group.values()))
    draws=np.random.default_rng(20261019).integers(0,len(groups),(2000,len(groups)))
    for main in primary:
        arrays=[]
        for method in [main['method'],'uniform']:
            rs=[r for r in pervideo if r['method']==method and r['budget_per_minute']=='6' and r['tolerance_s']=='1']
            a=np.array([[sum(int(r[k]) for r in rs if video_group[r['video_id']]==g) for k in ['tp','n_pred','n_ref']] for g in groups])
            s=a[draws].sum(axis=1);arrays.append(2*s[:,0]/np.maximum(1,s[:,1]+s[:,2]))
        delta=arrays[0]-arrays[1]
        paired.append(dict(method=main['method'],paired_delta_f1_ci_low=float(np.quantile(delta,.025)),paired_delta_f1_ci_high=float(np.quantile(delta,.975))))
    table(out/'paired_cluster_differences_vs_uniform.csv',paired)
    plt.rcParams.update({'font.size':10,'axes.spines.top':False,'axes.spines.right':False,'svg.fonttype':'none'})
    figures=out/'figures';figures.mkdir(exist_ok=True)
    selected=[r['method'] for r in primary[:5]]
    for baseline in ['hsv_tw5','pmsc_full_w5','uniform','random_seeded']:
        if baseline not in selected:selected.append(baseline)
    fig,ax=plt.subplots(figsize=(9,5))
    for method in selected:
        rs=sorted([r for r in aggregate if r['method']==method and r['tolerance_s']=='1'],key=lambda r:int(r['budget_per_minute']))
        ax.plot([int(r['budget_per_minute']) for r in rs],[float(r['f1']) for r in rs],marker='o',label=method)
    ax.set(xlabel='Requested boundary candidates / minute',ylabel='One-to-one boundary F1 (+/-1s)',ylim=(0,1),title='Same cohort, fixed budget sweep (not a held-out test)')
    ax.legend(fontsize=8,bbox_to_anchor=(1.02,1),loc='upper left');fig.tight_layout();fig.savefig(figures/'budget_f1.svg');fig.savefig(figures/'budget_f1.png',dpi=150);plt.close(fig)
    stress=read_csv(out/'dense_prediction_stress.csv');rs=[r for r in stress if r['synthetic_refinement']=='1']
    fig,axs=plt.subplots(1,2,figsize=(11,4.5))
    for field in ['precision','recall','f1']:
        axs[0].plot([int(r['candidates_per_minute']) for r in rs],[float(r[field]) for r in rs],marker='o',label=field)
    axs[0].set(xlabel='Uniform predictions / minute',ylabel='Score',ylim=(0,1.05),title='Dense prediction inflates recall, penalizes precision');axs[0].legend()
    x=np.arange(len(primary));axs[1].scatter([float(r['recall']) for r in primary],[float(r['label_macro_boundary_recall']) for r in primary])
    axs[1].plot([0,1],[0,1],ls='--',color='gray');axs[1].set(xlabel='Micro boundary recall',ylabel='Exact-label macro boundary recall',xlim=(0,1),ylim=(0,1),title='Each label receives equal weight')
    fig.tight_layout();fig.savefig(figures/'density_and_imbalance.svg');fig.savefig(figures/'density_and_imbalance.png',dpi=150);plt.close(fig)
    fig,ax=plt.subplots(figsize=(10,4.8))
    counts=read_csv(out/'label_distribution.csv')
    ax.bar(range(len(counts)),[int(r['segments']) for r in counts]);ax.set(xlabel='Exact normalized label rank',ylabel='Annotated intervals',title='Original labels retained; case/whitespace normalization only')
    fig.tight_layout();fig.savefig(figures/'label_long_tail.svg');fig.savefig(figures/'label_long_tail.png',dpi=150);plt.close(fig)
    dump(out/'analysis_summary.json',dict(primary_ranking=primary,paired_differences=paired,exploratory_correlations=trends,
         interpretation='No action-class prediction or robot training performed. No semantic segment F1/edit or robot success result.'))
    print(json.dumps(dict(status='complete',segment_conditions=len(segments),figures=3,top=primary[:3])))


if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('run_path',type=Path);analyze(ap.parse_args().run_path)
