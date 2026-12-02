"""Exercise new verifier view dispatch against all12predeclared pilot tables."""
from datetime import datetime,timezone
import argparse
import json
import subprocess
import numpy as np
from threadpoolctl import threadpool_limits
from search import HERE,ROOT,sha,dump
from query_score_archive import QueryScoreArchive
from projected_path_model import ProjectedPaths
from independent_segment_costs import costs,shortest_path_objective
from verify_segment_energy_tables import independent_templates


def main(diagnostic_id):
    assert '/' not in diagnostic_id and '\\' not in diagnostic_id and diagnostic_id not in ['.','..']
    out=HERE/'diagnostics'/diagnostic_id;out.mkdir(exist_ok=False)
    cfg=json.loads((HERE/'config_projected_path_search.json').read_text())
    pre=HERE/'diagnostics/20261021_projected_path_adapter_v1'
    adapter=json.loads((pre/'receipt.json').read_text());samples=json.loads((pre/'direct_cost_samples.json').read_text())
    assert sha(pre/'direct_cost_samples.json')==adapter['direct_cost_samples_sha256']
    archive=QueryScoreArchive(cfg['score_archive_run']);model=ProjectedPaths(archive,cfg)
    assert adapter['inputs']==model.receipt
    vid,fold=adapter['pilot_video_id'],adapter['pilot_fold'];rows=[];values=0;worst=gap=0.;paths=0
    # Bit-exact replay uses the original producer's two numerical threads.
    # Independent cdist and graph comparisons still use their distinct algorithms.
    with threadpool_limits(limits=2):
        for view in cfg['views']:
            inputs=model.views[view];bank=independent_templates(inputs,cfg);refs=inputs.references[fold,vid]
            half=np.concatenate([bank[fold,r][1] for r in refs]);duration=np.concatenate([bank[fold,r][2] for r in refs])
            for kind in cfg['interval_kinds']:
                family=view+'/'+kind;production,digest=model.energy(fold,vid,family)
                assert {s['table_sha256'] for s in samples if s['family']==family}=={digest}
                del model.cache[family]
                with threadpool_limits(limits=1):
                    one_thread,one_digest=model.energy(fold,vid,family)
                model.cache[family]=(production,digest)
                c=None if kind.startswith('query_') else half;d=None if c is None else duration
                independent=costs(inputs.moments[vid],model.edges,kind,c,d)
                upper=np.triu_indices(len(model.edges),1);error=float(np.max(abs(production[upper]-independent[upper])))
                thread_error=float(np.max(abs(production[upper]-one_thread[upper])))
                assert thread_error<2e-10
                np.testing.assert_allclose(production[upper],independent[upper],atol=2e-9,rtol=0)
                worst=max(worst,error);values+=len(upper[0])
                for objective in cfg['base_objectives']:
                    spec=dict(family='segment_path',energy_family=family,base_objective=objective,energy_weight=.3,score_floor=.5,spacing_s=1.,cap_per_min=None)
                    _,witness=model.predict(fold,model.inputs.items[vid],spec)
                    scores=model.controls.score(fold,vid,dict(family='frozen_joint75',base_objective=objective))
                    value=shortest_path_objective(model.edges,scores-.5,independent,.3,1.)
                    delta=abs(value-witness['objective']);assert delta<2e-8;gap=max(gap,delta);paths+=1
                rows.append(dict(family=family,production_table_sha256=digest,values=len(upper[0]),maximum_error=error,
                                 one_thread_table_sha256=one_digest,one_two_thread_maximum_difference=thread_error))
    assert len(rows)==12 and paths==24
    names=['probe_projected_cost_verifier.py','verify_projected_energy_tables.py','verify_projected_path_predictions.py',
           'verify_projected_path_selection.py','verify_projected_path_job.py','independent_segment_costs.py','verify_segment_energy_tables.py']
    dump(out/'receipt.json',dict(status='passed_verifier_preparation_only',created_utc=datetime.now(timezone.utc).isoformat(),
        execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        source_hashes={n:sha(HERE/n) for n in names},adapter_receipt_sha256=sha(pre/'receipt.json'),
        pilot_video_id=vid,pilot_fold=fold,full_tables=12,interval_values=values,independent_graph_optima=paths,
        maximum_cost_error=worst,maximum_objective_gap=gap,rows=rows,paid_calls=0,detector_metrics_computed=False,
        scope='Predeclared one-video pilot only;does not replace all-heldout postrun verification. No new detector scores or F1.'))
    print(json.dumps(dict(full_tables=12,values=values,graph_optima=paths,maximum_cost_error=worst,maximum_objective_gap=gap)),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--diagnostic-id',default='20261021_projected_cost_verifier_v1')
    main(parser.parse_args().diagnostic_id)
