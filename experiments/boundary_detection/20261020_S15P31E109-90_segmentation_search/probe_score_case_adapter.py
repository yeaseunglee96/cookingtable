"""Verify actual W54 configuration adapter before any detector grid metrics."""
import hashlib
import json
import math
import subprocess
import numpy as np
from search import HERE,ROOT,sha,dump
from query_score_archive import QueryScoreArchive
from score_case_model import ScoreCases,configurations
from relative_context import select_positive_candidates


def main():
    out=HERE/'diagnostics/20261020_score_case_adapter_v1';out.mkdir(exist_ok=False)
    cfgpath=HERE/'config_score_case_search.json';cfg=json.loads(cfgpath.read_text())
    archive=QueryScoreArchive(cfg['score_archive_run']);model=ScoreCases(archive,cfg)
    prep=HERE/'diagnostics'/cfg['preparation'];receipt=json.loads((prep/'receipt.json').read_text())
    assert json.loads(json.dumps(model.inputs.receipt))==receipt['inputs']
    for row in json.loads((prep/'descriptor_hashes.json').read_text()):
        x=model.inputs.features[row['fold'],row['video_id'],row['view']]
        assert hashlib.sha256(x.astype('<f8').tobytes()).hexdigest()==row['sha256']
    for row in json.loads((prep/'reference_cases.json').read_text()):
        actual=model.inputs.banks[row['fold'],row['video_id']]
        for k in ['positive','negative','unrepresented_reference_indices']:assert actual[k].tolist()==row[k]
    controls=0
    for item in archive.protocol['inputs']:
        vid=item['id'];f=archive.protocol['fold_by_video'][vid];anchors=archive.anchors[f,vid]
        for objective in cfg['base_objectives']:
            spec=dict(family='frozen_joint75',base_objective=objective);resolved=model.resolved(f,spec)
            cap=None if resolved['cap_per_min'] is None else math.ceil(item['duration_s']/60*resolved['cap_per_min'])
            pred=select_positive_candidates(anchors,model.score(f,vid,spec),resolved['spacing_s'],resolved['score_floor'],cap)
            np.testing.assert_array_equal(pred,model.expected[objective,vid]);controls+=1
    for row in json.loads((prep/'pilot_checks.json').read_text()):
        score=model.query(row['fold'],row['video_id'],row['view'],row['aggregation'])
        assert hashlib.sha256(score.astype('<f8').tobytes()).hexdigest()==row['score_sha256']
        for objective in cfg['base_objectives']:
            base=model.score(row['fold'],row['video_id'],dict(family='frozen_joint75',base_objective=objective))
            for w in cfg['case_weights']:
                spec=dict(family='score_case',feature_view=row['view'],aggregation=row['aggregation'],base_objective=objective,case_weight=w)
                np.testing.assert_allclose(model.score(row['fold'],row['video_id'],spec),(1-w)*base+w*score,atol=1e-14,rtol=0)
    names=['score_case_model.py','score_case_inputs.py','score_case_neighbors.py','score_case_features.py','probe_score_case_adapter.py','config_score_case_search.json']
    proof=dict(status='passed',execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),config_sha256=sha(cfgpath),source_hashes={n:sha(HERE/n) for n in names},descriptor_tables_exact=512,case_banks_exact=96,pilot_arrays_exact=32,control_arrays_exact=controls,configurations=len(configurations(cfg)),detector_metrics_computed=False,paid_calls=0)
    dump(out/'receipt.json',proof);print(json.dumps(proof),flush=True)


if __name__=='__main__':main()
