"""Post-hoc fixed-case feature traces;never a detector or new annotation."""
import csv
import json
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
from search import HERE,ROOT,sha,dump,table


def main():
    source=HERE/'feature_sets/20261020_tile_content_profiles_v1';assert json.loads((source/'independent_cache_validation.json').read_text())['status']=='passed'
    receipts=json.loads((source/'receipts.json').read_text())
    cases=[('714664eea0a8',108.3,'human reference','20261020_wave40_label_text_states32/t/visual_cases.json'),
           ('6cf7b104c50e',167.,'human reference','20261020_wave40_label_text_states32/t/visual_cases.json'),
           ('ca2f567d41c9',263.5,'old unmatched prediction','20261020_wave39_profile_shapes32/false_positive_review/cases.json'),
           ('ae125f5dd5b3',240.,'old unmatched prediction','20261020_wave40_label_text_states32/t/false_positive_review/cases.json')]
    out=HERE/'diagnostics/20261020_tile_content_fixed_cases_v1';out.mkdir(exist_ok=False);rows=[];evidence=[]
    plt.rcParams.update({'svg.fonttype':'none','svg.hashsalt':'S15P31E109-90-tile-content-v1','axes.spines.top':False,'axes.spines.right':False})
    fig,axes=plt.subplots(4,1,figsize=(9,10),sharex=True);names=['same position','bijective assignment','symmetric nearest']
    for ax,(vid,t,kind,case_path) in zip(axes,cases):
        path=HERE/'runs'/case_path;metadata=json.loads(path.read_text());matches=[c for c in metadata if c['video_id']==vid and abs(c.get('reference_time_s',c.get('prediction_time_s'))-t)<1e-9];assert len(matches)==1;case=matches[0]
        image=path.parent/case['image'];review=path.parent/'agent_review_complete.json';reviewed=json.loads(review.read_text());assert reviewed['status']=='agent_sampled_frame_review_complete'
        assert sha(image)==case['image_sha256']==reviewed['image_hashes'][case['image']]
        record=receipts[vid];assert sha(ROOT/record['source'])==record['sha256']
        with np.load(ROOT/record['source']) as f:times=f['source_times'];scores=f['scores_2fps'][:,1,:];valid=f['valid_comparisons'][:,1]
        index=int(np.argmin(abs(times-t)));assert valid[index];keep=(times>=t-5)&(times<=t+5)
        for j,name in enumerate(names):ax.plot(times[keep]-t,scores[keep,j],label=name)
        ax.axvline(0,color='black',linestyle='--',linewidth=.8);ax.set_title(f'{vid}: {t:g}s ({kind})',loc='left');ax.set_ylabel('mean cosine cost')
        rows.append(dict(video_id=vid,case_time_s=t,case_type=kind,nearest_native_time_s=float(times[index]),fixed=float(scores[index,0]),assignment=float(scores[index,1]),nearest=float(scores[index,2])))
        evidence.append(dict(case=case_path,case_sha256=sha(path),image=image.relative_to(HERE).as_posix(),image_sha256=sha(image),review_receipt=review.relative_to(HERE).as_posix(),review_receipt_sha256=sha(review),feature_sha256=record['sha256']))
    axes[0].legend(loc='upper right');axes[-1].set_xlabel('Seconds relative to fixed inspected event');fig.tight_layout();fig.savefig(out/'traces.svg');fig.savefig(out/'traces.png',dpi=140);plt.close(fig);table(out/'values.csv',rows)
    lines=['# Fixed inspected cases:tile-content features','',
           'Post-hoc4-case feature inspection,not detector predictions,semantic accuracy or a benchmark. Cases reuse SHA-verified previous agent frame reviews. No new decoding,inference,training or paid calls. Human labels and85% targets unchanged.','',
           'Traces show raw1-second left/right windows with a1-second central gap,at the original2fps grid. The vertical marker is a human reference or a previously unmatched prediction from another detector. It is not a cut proposed by this cache. Each method averages16 cosine costs;normalization and68-dimensional motifs are not plotted.','',
           '![Raw feature traces](traces.svg)','',
           '| Video | Fixed event | Nearest native sample | Same position | Assignment | Nearest |','|---|---:|---:|---:|---:|---:|']
    for row in rows:lines.append(f"| {row['video_id']} | {row['case_time_s']:.3f}s | {row['nearest_native_time_s']:.3f}s | {row['fixed']:.6f} | {row['assignment']:.6f} | {row['nearest']:.6f} |")
    lines+=['','Assignment/nearest costs cannot exceed fixed-position costs before separate channel normalization. Smaller values alone do not establish better boundary discrimination. The four hand-picked development examples cannot estimate generalization or overall error rates.','']
    for entry in evidence:lines.append(f"- [Previously reviewed frame sheet](../../{entry['image']}); [review receipt](../../{entry['review_receipt']}).")
    (out/'report.md').write_text('\n'.join(lines),encoding='utf-8')
    dump(out/'receipt.json',dict(status='fixed_case_feature_trace_complete',cases=4,source_protocol_sha256=sha(source/'protocol.json'),source_independent_validation_sha256=sha(source/'independent_cache_validation.json'),evidence=evidence,values_sha256=sha(out/'values.csv'),report_sha256=sha(out/'report.md'),figure_sha256=sha(out/'traces.svg'),generator_sha256=sha(Path(__file__)),scope='Four fixed development examples only;not a detector or segmentation benchmark. Original frame sheets reused by hash,not newly human reviewed.',new_model_forwards=0,new_decoded_frames=0,paid_calls=0))
    print(json.dumps(rows),flush=True)


if __name__=='__main__':main()
