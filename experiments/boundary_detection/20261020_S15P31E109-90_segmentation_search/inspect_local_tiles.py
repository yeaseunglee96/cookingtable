"""Four fixed reviewed W43 scenes;local feature traces,not detector results."""
import json
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
import numpy as np
from search import HERE,ROOT,sha,dump,table


def main():
    source=HERE/'feature_sets/20261020_local_tile_profiles_v1';assert json.loads((source/'independent_cache_validation.json').read_text())['status']=='passed'
    records=json.loads((source/'receipts.json').read_text());run=HERE/'runs/20261020_wave43_late_profiles32'
    cases=[('237df28acd31',233.,'counter wiping','e/false_positive_review/cases.json','prediction_time_s'),('dccab305e722',65.,'vegetable addition','e/visual_cases.json','reference_time_s'),('1664b84896bf',61.5,'rare-label missed action','recall_tradeoff_cases/cases.json','reference_time_s'),('42eb79bb7b8d',9.,'oil addition to waiting','recall_tradeoff_cases/cases.json','reference_time_s')]
    out=HERE/'diagnostics/20261020_local_tile_fixed_cases_v1';out.mkdir(exist_ok=False);rows=[];evidence=[];loaded=[]
    for vid,t,title,relative,key in cases:
        path=run/relative;matches=[c for c in json.loads(path.read_text()) if c['video_id']==vid and abs(c[key]-t)<1e-9];assert len(matches)==1;c=matches[0]
        review_path=path.parent/'agent_review_complete.json';review=json.loads(review_path.read_text());image=path.parent/c['image'];assert review['status']=='agent_sampled_frame_review_complete' and sha(image)==c['image_sha256']==review['image_hashes'][c['image']]
        review_text=path.parent/('visual_review.md' if (path.parent/'visual_review.md').exists() else 'review.md');assert sha(review_text)==review['review_sha256']
        record=records[vid];assert sha(ROOT/record['source'])==record['sha256']
        with np.load(ROOT/record['source']) as f:times=f['source_times'];scores=f['scores_2fps'][:,1,:];costs=f['tile_costs_2fps'][:,1,:];valid=f['valid_comparisons'][:,1]
        index=int(np.argmin(abs(times-t)));assert valid[index];keep=(times>=t-5)&(times<=t+5)
        loaded.append((vid,t,title,times,scores,costs,index,keep))
        rows.append(dict(video_id=vid,event_s=t,native_sample_s=float(times[index]),comparison_window_s=1,comparison_gap_s=1,**{name:float(scores[index,i]) for i,name in enumerate(['fixed4','center4','top4','contrast4'])}))
        evidence.append(dict(video_id=vid,event_s=t,case_source=path.relative_to(HERE).as_posix(),case_source_sha256=sha(path),source_image=image.relative_to(HERE).as_posix(),image_sha256=sha(image),prior_agent_review=review_path.relative_to(HERE).as_posix(),prior_agent_review_sha256=sha(review_path),source_feature_sha256=record['sha256']))
    plt.rcParams.update({'svg.fonttype':'none','svg.hashsalt':'S15P31E109-90-local-tiles','axes.spines.top':False,'axes.spines.right':False})
    fig,axes=plt.subplots(4,2,figsize=(11,12),gridspec_kw={'width_ratios':[2.4,1]},layout='constrained');vmax=max(float(x[5][x[6]].max()) for x in loaded)
    for row,(vid,t,title,times,scores,costs,index,keep) in enumerate(loaded):
        ax=axes[row,0]
        for i,name in enumerate(['all16 control','center4','top4','positive center-outer']):ax.plot(times[keep]-t,scores[keep,i],marker='.',label=name)
        ax.axvline(0,color='black',linestyle='--',alpha=.4);ax.set_title(f'{vid} / {t:g}s / {title}');ax.set_ylabel('Raw cosine cost');ax.set_xlabel('Seconds relative to saved event');ax.grid(alpha=.2)
        if row==0:ax.legend(fontsize=8)
        ax=axes[row,1];im=ax.imshow(costs[index].reshape(4,4),vmin=0,vmax=max(vmax,1e-12),cmap='magma');ax.add_patch(Rectangle((.5,.5),2,2,fill=False,edgecolor='cyan',linewidth=2));ax.set_title(f'1s window / 1s gap / {times[index]:g}s');ax.set_xticks(range(4));ax.set_yticks(range(4))
        for k,value in enumerate(costs[index]):ax.text(k%4,k//4,f'{k}\n{value:.3f}',ha='center',va='center',fontsize=8,color='white' if value<vmax*.6 else 'black')
    fig.colorbar(im,ax=axes[:,1],label='Same-position tile cost');fig.savefig(out/'traces.svg');fig.savefig(out/'traces.png',dpi=130);plt.close(fig)
    table(out/'raw_samples.csv',rows);dump(out/'evidence.json',evidence)
    lines=['# Fixed-case local spatial feature traces','','Four previously agent-reviewed W43 contact sheets reused by exact hashes. No new human review,full playback or decoding. This is a post-hoc feature diagnostic,not segmentation performance.','', '| Scene | Native sample | All16 control | Center4 | Top4 | Positive center-outer |','|---|---:|---:|---:|---:|---:|']
    for r in rows:lines.append(f"| {r['video_id']} / {r['event_s']:g}s | {r['native_sample_s']:g}s | {r['fixed4']:.6f} | {r['center4']:.6f} | {r['top4']:.6f} | {r['contrast4']:.6f} |")
    lines+=['','![Raw curves and tile costs](traces.svg)','','Fixed comparison is1s windows with1s central gap. Raw cosine costs are not probabilities or accuracy. Cyan box marks fixed center4 indices,not detected pan boundaries. All descriptors can retain global context. Do not infer population error reduction or F1 from these four cases.','']
    (out/'report.md').write_text('\n'.join(lines),encoding='utf-8')
    dump(out/'receipt.json',dict(status='fixed_case_features_inspected',cases=4,report_sha256=sha(out/'report.md'),figure_sha256=sha(out/'traces.svg'),evidence_sha256=sha(out/'evidence.json'),table_sha256=sha(out/'raw_samples.csv'),source_validation_sha256=sha(source/'independent_cache_validation.json'),generator_sha256=sha(Path(__file__)),scope='Post-hoc fixed scenes only. Prior reviewed image bytes verified;no new detector,human review or full playback. No representative error rate.',new_model_forwards=0,new_decoded_frames=0,paid_calls=0))
    print(json.dumps(rows),flush=True)


if __name__=='__main__':main()
