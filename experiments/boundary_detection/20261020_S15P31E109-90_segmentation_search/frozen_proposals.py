"""Read the exact previously audited label-blind proposal bank; no GT selection."""
import gzip
import json
import numpy as np
from search import HERE,sha
from adaptive_proposal_fusion import distinct_proposals


def load_pools(items,folds):
    source=HERE/'runs/20261020_wave19_late_fusion_all32'
    diagnostic=json.loads((HERE/'diagnostics/20261020_candidate_coverage_v2/receipt.json').read_text(encoding='utf-8'))
    assert sha(source/'protocol.json')==diagnostic['source_protocol_sha256']
    assert sha(source/'base_choices.json')==diagnostic['source_choices_sha256']
    original=json.loads((source/'protocol.json').read_text(encoding='utf-8'))
    assert original['fold_by_video']==folds
    old={i['id']:i for i in original['inputs']}
    assert len(items)==len(old)==32
    assert all(old[i['id']]['label_sha256']==i['label_sha256'] and old[i['id']]['video_sha256']==i['video_sha256'] for i in items)
    choices=json.loads((source/'base_choices.json').read_text(encoding='utf-8'))
    runs=original['config']['source_runs']
    assert set(runs)=={'20261020_wave1_peaks_cpd','20261020_wave2_activity_slopes','20261020_wave3_spatial8','20261020_wave6_state_activity_fusion','20261020_wave12_local_flow','20261020_wave17_audio_fusion','20261020_wave8_local_embeddings_full32','20261020_wave14_clip_states_full32','20261020_wave16_embedding_residuals_full32'}
    wanted={(r['source_run'],r['source_config_id']) for r in choices};predictions={};hashes={}
    for run in runs:
        path=HERE/'runs'/run/'predictions.jsonl.gz';hashes[run]=sha(path)
        assert hashes[run]==diagnostic['prediction_hashes'][run]
        with gzip.open(path,'rt',encoding='utf-8') as stream:
            for line in stream:
                r=json.loads(line);key=(run,r['config_id'])
                if key in wanted:predictions[key,r['video_id']]=r['times_s']
    pools={};records=[];validation_count=0
    for fold in range(4):
        for item in items:
            vid=item['id'];sources=[]
            for run in runs:
                leaves=[r for r in choices if r['fold']==fold and r['source_run']==run]
                assert len(leaves)==4
                times=sorted({t for r in leaves for t in predictions[(run,r['source_config_id']),vid]})
                sources.append((run,times))
            sources=distinct_proposals(sources)
            anchors=np.asarray(sorted({t for _,times in sources for t in times}),float)
            assert np.isfinite(anchors).all() and np.all(anchors>0) and np.all(anchors<item['duration_s'])
            pools[fold,vid]=dict(anchors=anchors,sources=sources)
            is_validation=folds[vid]==fold
            if is_validation:validation_count+=len(anchors)
            records.append(dict(outer_fold=fold,video_id=vid,is_validation=is_validation,
                union_times_s=anchors.tolist(),sources=[dict(source=name,times_s=times) for name,times in sources]))
    assert validation_count==6807,'Preserve the previously audited proposal bank exactly'
    receipt=dict(source_run=source.name,source_protocol_sha256=sha(source/'protocol.json'),choices_sha256=sha(source/'base_choices.json'),
        input_prediction_hashes=hashes,query_pools=len(pools),validation_candidates=validation_count,
        scope='Same four training-selected leaf policies per label-blind source family. No GT-exemplar detector proposals. Exact list deduplication affects support votes,not union positions. Training leaf selection shares the outer-training pool with later selection; current cohort development-exposed.')
    return pools,records,receipt
