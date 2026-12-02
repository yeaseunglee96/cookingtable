"""Actual W55 integration before detector F1;reuse validated32pilot cost hashes."""
import json
import subprocess
import numpy as np
from threadpoolctl import threadpool_limits
from search import HERE,ROOT,sha,dump
from query_score_archive import QueryScoreArchive
from segment_path_model import SegmentPaths
from segment_path_decoder import decode
from segment_path_grid import configurations


def main():
    out=HERE/'diagnostics/20261020_segment_path_adapter_v1';out.mkdir(exist_ok=False)
    cfg=json.loads((HERE/'config_segment_path_search.json').read_text());archive=QueryScoreArchive(cfg['score_archive_run']);model=SegmentPaths(archive,cfg)
    controls=0;tables=0;paths=0
    for item in archive.protocol['inputs']:
        f=archive.protocol['fold_by_video'][item['id']]
        for objective in cfg['base_objectives']:
            pred,witness=model.predict(f,item,dict(family='frozen_joint75',base_objective=objective))
            np.testing.assert_array_equal(pred,model.expected[objective,item['id']]);controls+=1
    whole=json.loads((HERE/'diagnostics'/cfg['whole_preparation']/'pilot_checks.json').read_text());ordered=json.loads((HERE/'diagnostics'/cfg['ordered_preparation']/'pilot_checks.json').read_text())
    mapping={'query_sse':'query_whole','query_half_sse':'query_halves'}
    for alpha,short in [('0','0'),('0.25','025'),('1','1')]:
        mapping['reference_alpha'+alpha]='reference_whole_a'+short;mapping['reference_halves_alpha'+alpha]='reference_halves_a'+short
    with threadpool_limits(limits=2):
        for row in whole+ordered:
            f,vid,family=row['fold'],row['video_id'],mapping[row['method']];cost,digest=model.energy(f,vid,family)
            assert digest==row['energy_sha256'];tables+=1
            for objective in cfg['base_objectives']:
                spec=dict(family='segment_path',energy_family=family,base_objective=objective,energy_weight=.3,score_floor=.5,spacing_s=1.,cap_per_min=None)
                times,witness=model.predict(f,model.inputs.items[vid],spec)
                scores=model.controls.score(f,vid,dict(family='frozen_joint75',base_objective=objective))
                scalar=decode(model.edges,scores-.5,cost,.3,1.,None)
                np.testing.assert_array_equal(times,scalar['times']);assert abs(witness['objective']-scalar['objective'])<=1e-9;paths+=1
    assert controls==64 and tables==32 and paths==64 and len(configurations(cfg))==596
    names=['segment_path_model.py','segment_path_grid.py','segment_path_fast.py','probe_segment_path_adapter.py','config_segment_path_search.json']
    proof=dict(status='passed',execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),source_hashes={n:sha(HERE/n) for n in names},config_sha256=sha(HERE/'config_segment_path_search.json'),inputs=model.receipt,control_arrays_exact=64,preparation_cost_tables_exact=32,scalar_fast_path_arrays_exact=64,configurations=596,detector_metrics_computed=False,paid_calls=0)
    dump(out/'receipt.json',proof);print(json.dumps({k:proof[k] for k in ['status','control_arrays_exact','preparation_cost_tables_exact','scalar_fast_path_arrays_exact','configurations','detector_metrics_computed']}),flush=True)


if __name__=='__main__':main()
