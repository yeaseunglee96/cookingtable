"""Oracle location-support ceiling only;never a deployable detector score."""
from datetime import datetime, timezone
from pathlib import Path
import subprocess
import time
import networkx as nx
from search import HERE, ROOT, sha, dump, table
from query_score_archive import QueryScoreArchive
from selected_tolerance_diagnostic import greedy_count


def main():
    out=HERE/'diagnostics/20261020_candidate_support_v1';out.mkdir(exist_ok=False);start=time.perf_counter()
    commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
    archive=QueryScoreArchive('20261020_wave36_query_calibration32');rows=[];missing=[];witnesses=[]
    for item in archive.protocol['inputs']:
        vid=item['id'];anchors=archive.anchors[archive.protocol['fold_by_video'][vid],vid]
        truth=[r['time_s'] for r in item['boundaries']];graph=nx.Graph()
        for g,t in enumerate(truth):
            nearest=min(abs(float(a)-t) for a in anchors)
            if nearest>1+1e-9:missing.append(dict(video_id=vid,reference_index=g,time_s=t,nearest_candidate_distance_s=nearest,label=item['boundaries'][g]['raw_label']))
            for p,a in enumerate(anchors):
                if abs(a-t)<=1+1e-9:graph.add_edge(('g',g),('p',p))
        matching=nx.max_weight_matching(graph,maxcardinality=True);pairs=[]
        for a,b in matching:
            g,p=(a[1],b[1]) if a[0]=='g' else (b[1],a[1]);pairs.append((g,p))
        pairs.sort();tp=len(pairs)
        assert tp==greedy_count(anchors,truth,1)
        assert len({g for g,p in pairs})==len({p for g,p in pairs})==tp
        assert all(abs(float(anchors[p])-truth[g])<=1+1e-9 for g,p in pairs)
        rows.append(dict(video_id=vid,candidates=len(anchors),references=len(truth),maximum_tp=tp,
            references_with_no_candidate=sum(r['video_id']==vid for r in missing),maximum_candidate_gap_s=max(float(b-a) for a,b in zip(anchors,anchors[1:]))))
        witnesses.append(dict(video_id=vid,matched=[dict(reference_index=g,candidate_index=p,candidate_time_s=float(anchors[p]),reference_time_s=truth[g]) for g,p in pairs]))
    tp=sum(r['maximum_tp'] for r in rows);refs=sum(r['references'] for r in rows);count=sum(r['candidates'] for r in rows)
    assert len(rows)==32 and refs==419 and count==6807
    assert all(sha(ROOT/r['label'])==r['label_sha256'] for r in archive.protocol['inputs'])
    table(out/'per_video.csv',rows);dump(out/'no_candidate_references.json',missing);dump(out/'matching_witnesses.json',witnesses)
    # Target85%=17/20:23TP-17FP>=17G. Integer arithmetic avoids floor rounding.
    frontier=[dict(tp=t,max_fp_at_target=(23*t-17*refs)//17,fn=refs-t) for t in range(tp+1) if 23*t>=17*refs]
    table(out/'necessary_85pct_frontier.csv',frontier)
    ceiling=2*tp/(tp+refs)
    (out/'README.md').write_text(f'''# Candidate location support,not detector performance

The fixed held-out query pools contain{count}candidate timestamps for{refs}human
boundaries across32videos. Maximum-cardinality1s matching supports{tp}boundaries.
{len(missing)}references have no candidate within1s;the remaining unmatched count
also includes competition for candidate positions. Per-video graph matching is
independently checked by sorted1D greedy matching and saved witnesses.

If an oracle chooses only matched positions,precision is1 and relaxed best F1 is
{ceiling:.8%}. This ignores score ordering,spacing,caps and training selection.
It is a location-support ceiling,not a usable detector or evidence of generalization.
It does not bound new candidate generation or different references.

This ceiling exceeds85%,so missing candidate positions alone do not explain the
observed52.37% boundary F1. At least{frontier[0]['tp']}TP are needed for85% even at
zero FP. The exact integer necessary frontier is saved in CSV. This does not imply
those TP/FP combinations are attainable by the current features or decoder.

Human density and label hashes are unchanged. This oracle diagnostic uses GT for
analysis only;never feed its matched positions/counts into a prospective score.
No new video decode,model inference,head training or paid API call.
''',encoding='utf-8')
    names=['diagnose_candidate_support.py','query_score_archive.py','selected_tolerance_diagnostic.py']
    dump(out/'receipt.json',dict(status='passed',execution_code_commit=commit,created_utc=datetime.now(timezone.utc).isoformat(),source_hashes={n:sha(HERE/n) for n in names},
        archive=archive.receipt,videos=32,candidates=count,references=refs,maximum_tp=tp,no_candidate_references=len(missing),relaxed_oracle_f1=ceiling,
        necessary_minimum_tp_at_85pct=frontier[0]['tp'],outputs={n:sha(out/n) for n in ['per_video.csv','no_candidate_references.json','matching_witnesses.json','necessary_85pct_frontier.csv','README.md']},
        seconds=time.perf_counter()-start,new_model_forwards=0,paid_calls=0,completed_detector_benchmark=False))
    print(dict(status='passed',maximum_tp=tp,no_candidate_references=len(missing),relaxed_oracle_f1=ceiling))


if __name__=='__main__':main()
