"""Lossless exact-label partition and return motifs, without semantic inference.

This saved-output diagnostic does not smooth labels, erase brief events, choose
thresholds, score references, call a model, or alter a producer/registry run.
"""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

HERE=Path(__file__).resolve().parent
SOURCE=HERE/'runs/d2/contextual-label-draft.json'
OUT=HERE/'runs/d2-structure1'


def digest(data):
    return hashlib.sha256(data).hexdigest()


def main():
    assert not OUT.exists(), 'Preserve completed diagnostic; choose an explicit new analysis version.'
    before=SOURCE.read_bytes()
    draft=json.loads(before)
    assert draft['status']=='complete' and draft['human_reviewed'] is False
    rows=draft['observations']
    assert 0<len(rows)<=600 and [r['sample_index'] for r in rows]==list(range(len(rows)))
    segments=[]
    start=0
    for i in range(1,len(rows)+1):
        if i==len(rows) or rows[i]['label']!=rows[start]['label']:
            segments.append({'segment_index':len(segments),'sample_start':start,'sample_end_exclusive':i,
                             'sample_count':i-start,'label':rows[start]['label'],
                             'target_start_s':rows[start]['target_time_s'],
                             'last_sample_original_pts_time_s':rows[i-1]['original_pts_time_s']})
            start=i
    expanded=[s['label'] for s in segments for _ in range(s['sample_count'])]
    coverage=[i for s in segments for i in range(s['sample_start'],s['sample_end_exclusive'])]
    assert expanded==[r['label'] for r in rows]
    assert coverage==list(range(len(rows)))
    motifs=[]
    for i in range(1,len(segments)-1):
        a,b,c=segments[i-1:i+2]
        if a['label']==c['label']:
            motifs.append({'left_segment_index':i-1,'middle_segment_index':i,'right_segment_index':i+1,
                           'return_label':a['label'],'intervening_label':b['label'],
                           'intervening_sample_count':b['sample_count'],
                           'interpretation':'Exact A-B-A string motif only; not proof that B is transient, false, visible or semantically an event. Never remove it automatically.'})
    assert SOURCE.read_bytes()==before
    result={'schema_version':'robotable.saved-label-structure.v1','created_at':datetime.now(timezone.utc).isoformat(),
            'producer_run_key':'d2/contextual-exact-label-grid','analysis_id':'d2-structure1',
            'source_native_sha256':digest(before),'source_sha256':draft['source']['video_sha256'],
            'code_sha256':digest(Path(__file__).read_bytes()),'sample_count':len(rows),
            'segments':segments,'return_motifs':motifs,
            'roundtrip_exact_labels_pass':True,'ordered_partition_pass':True,'original_source_unchanged':True,
            'scope':'Lossless partition of exact label strings on sampled target indices. Full frame fields and descriptions remain in immutable source. Sample count is not exact continuous event duration; no interpolation or visual verification.',
            'thresholds':None,'reference_labels_used':False,'quality_score':None,
            'human_reviewed':False,'adopted':False,'new_model_calls':0,'registry_mutations':0,
            'hypothesis':'Stage and brief-event state may need separate representation, but deleting short A-B-A motifs would lose visible-event candidates. This audit preserves all candidates and makes no semantic decision.',
            'next_attempt':'Specify a lossless consumer representation of stage state and event observations; require independent semantic review before any candidate suppression or model adoption.'}
    OUT.mkdir()
    (OUT/'result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'samples':len(rows),'segments':len(segments),'return_motifs':len(motifs),'roundtrip':'PASS','ordered_partition':'PASS','model_calls':0,'registry_mutations':0}))


if __name__=='__main__':
    main()
