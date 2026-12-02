"""Post-hoc trace of saved false-positive cuts to unverified CLIP text switches."""
import argparse
import gzip
import json
import math
from pathlib import Path
import numpy as np
from search import HERE,ROOT,base,sha,dump,refine


def main(run):
    source=HERE/'runs'/run;folder=source/'t/false_positive_review';target=folder/'decoded_state_trace.json';assert not target.exists()
    protocol=json.loads((source/'protocol.json').read_text());specs=json.loads((source/'configurations.json').read_text())['configs']
    cases=json.loads((folder/'cases.json').read_text());pools={(p['outer_fold'],p['query_video']):p for p in json.loads((source/'vocabulary_pools.json').read_text())}
    wanted={}
    for case in cases:
        spec=specs[case['config_id']];assert spec['vocabulary']=='training_labels';fold=protocol['fold_by_video'][case['video_id']]
        key=fold,case['video_id'],spec['calibration'],spec['smoothing_s'],spec['minimum_s'],spec['switch_penalty'];wanted[key]=None
    with gzip.open(source/'decoded_paths.jsonl.gz','rt',encoding='utf-8') as stream:
        for line in stream:
            row=json.loads(line)
            if row['vocabulary']!='training_labels':continue
            key=row['outer_fold'],row['video_id'],row['calibration'],row['smoothing_s'],row['minimum_s'],row['switch_penalty']
            if key in wanted:wanted[key]=row
    assert all(r is not None for r in wanted.values());items={i['id']:i for i in protocol['inputs']};records=[];hsv={}
    for case in cases:
        vid=case['video_id'];fold=protocol['fold_by_video'][vid];spec=specs[case['config_id']];path=wanted[fold,vid,spec['calibration'],spec['smoothing_s'],spec['minimum_s'],spec['switch_penalty']]
        if vid not in hsv:
            r=protocol['text_state_inputs']['records'][vid];assert sha(ROOT/r['hsv_source'])==r['hsv_sha256'];hsv[vid]=base.signals(dict(np.load(ROOT/r['hsv_source'])))['hsv_full']
        labels=pools[fold,vid]['labels'];matched=[]
        for index,edge in enumerate(path['edges'][1:-1],start=1):
            raw=edge/2
            if abs(raw-case['prediction_time_s'])>spec['refine_radius_s']+1e-9:continue
            refined=refine([raw],hsv[vid],spec['refine_radius_s'],items[vid]['duration_s'])
            if len(refined) and math.isclose(float(refined[0]),case['prediction_time_s'],abs_tol=1e-9):
                matched.append(dict(raw_state_edge_s=raw,before_text=labels[path['state_local_ids'][index-1]],after_text=labels[path['state_local_ids'][index]]))
        assert matched,(vid,case['prediction_time_s'])
        records.append(dict(video_id=vid,config_id=case['config_id'],prediction_time_s=case['prediction_time_s'],active_reference_segments=case['active_reference_segments'],source_state_edges=matched))
    dump(target,dict(status='saved_path_trace_complete',cases=records,source_hashes={n:sha(source/n) for n in ['decoded_paths.jsonl.gz','configurations.json','vocabulary_pools.json','t/false_positive_review/cases.json']},generator_sha256=sha(Path(__file__)),model_calls=0,paid_calls=0,scope='Post-hoc deterministic link to saved unverified decoded text names. Not semantic accuracy,human labels,new decoding or independent experiment.'))
    print(json.dumps(records,ensure_ascii=False),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('run');main(parser.parse_args().run)
