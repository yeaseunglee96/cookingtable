"""All W56 constraints/witnesses and independent selected global graph optima."""
import argparse
import csv
import gzip
import itertools
import json
import math
from pathlib import Path
import networkx as nx
import numpy as np
from search import HERE,ROOT,sha,dump
from query_score_archive import QueryScoreArchive
from border_change_model import FrozenJointControls
from projected_path_grid import configurations
from independent_segment_costs import shortest_path_objective
from verify_calibrated_selection import optimum


def read(path):
    with path.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))


def main(run):
    folder=HERE/'runs'/run;target=folder/'segment_path_prediction_validation.json';assert not target.exists()
    protocol=json.loads((folder/'protocol.json').read_text());cfg=protocol['config'];families=[v+'/'+k for v,k in itertools.product(cfg['views'],cfg['interval_kinds'])];energy_proof=json.loads((folder/'interval_energy_validation.json').read_text())
    assert energy_proof['status']=='passed' and energy_proof['heldout_tables_fully_recomputed']==384
    assert all(sha(folder/n)==h for n,h in energy_proof['input_hashes'].items()) and all(sha(HERE/n)==h for n,h in energy_proof['source_hashes'].items())
    assert all(sha(HERE/n)==h for n,h in protocol['dependencies'].items())
    assert sha(HERE/protocol['config_file'])==protocol['config_sha256']
    archive=QueryScoreArchive(cfg['score_archive_run']);model=FrozenJointControls(archive,cfg)
    assert all(protocol['content_features'][k]==v for k,v in model.receipt.items())
    configs=json.loads((folder/'configurations.json').read_text())['configs'];assert configs==configurations(cfg)
    manifest_path=folder/'independent_energy_cache_manifest.json';assert sha(manifest_path)==energy_proof['manifest_sha256']
    manifest={r['video_id']:r for r in json.loads(manifest_path.read_text())};assert len(manifest)==32
    items={r['id']:r for r in protocol['inputs']};folds=protocol['fold_by_video']
    rows=read(folder/'crossfit_per_video_scores.csv')+read(folder/'family_conditions/crossfit_per_video_scores.csv');assert len(rows)==896
    wanted={(r['config_id'],r['video_id']) for r in rows};allkeys=set();saved={};control_keys=[];score_cache={};current=None;energies={};maximum=0.;global_optima=baseline_optima=0;negative_cut_predictions=0
    with gzip.open(folder/'predictions.jsonl.gz','rt',encoding='utf-8') as stream:
        for line in stream:
            r=json.loads(line);ident,vid=r['config_id'],r['video_id'];key=ident,vid;assert key not in allkeys;allkeys.add(key)
            item=items[vid];f=folds[vid];spec=configs[ident];resolved=model.resolved(f,spec);times=r['times_s'];witness=r['witness'];anchors=archive.anchors[f,vid];edges=np.r_[0,anchors,item['duration_s']]
            assert times==sorted(set(times)) and all(0<t<item['duration_s'] for t in times) and set(times)<=set(anchors)
            assert all(b-a>=resolved['spacing_s']-1e-9 for a,b in zip(times,times[1:]))
            skey=vid,spec['base_objective']
            if skey not in score_cache:score_cache[skey]=model.score(f,vid,dict(family='frozen_joint75',base_objective=spec['base_objective']))
            scores=score_cache[skey];utility=scores-resolved['score_floor'];idx=[int(np.searchsorted(anchors,t)) for t in times]
            if spec['family']=='segment_path':
                assert spec['cap_per_min'] is None and witness['decoder']=='vectorized_uncapped_interval_dag'
                if current!=vid:
                    path=folder/manifest[vid]['path'];assert sha(path)==manifest[vid]['sha256'];assert manifest[vid]['fold']==f
                    with np.load(path) as data:energies={n:data[n] for n in families}
                    current=vid
                energy=energies[spec['energy_family']];path=[0]+[i+1 for i in idx]+[len(edges)-1];parts=[float(energy[i,j]) for i,j in zip(path,path[1:])]
                np.testing.assert_allclose(parts,witness['path_edge_energies'],atol=2e-9,rtol=0)
                assert abs(sum(parts)-witness['total_energy'])<=2e-8
                value=float(utility[idx].sum())-spec['energy_weight']*sum(parts)
                assert abs(value-witness['objective'])<=2e-8 and witness['negative_utility_cuts']==sum(utility[i]<0 for i in idx)
                negative_cut_predictions+=int(witness['negative_utility_cuts']>0)
                if key in wanted:
                    expected=shortest_path_objective(edges,utility,energy,spec['energy_weight'],spec['spacing_s'])
                    gap=abs(expected-value);assert gap<=2e-8,(key,gap);maximum=max(maximum,gap);global_optima+=1
            else:
                assert witness['decoder']=='original_positive_candidate_dp' and all(utility[i]>0 for i in idx)
                cap=None if resolved['cap_per_min'] is None else math.ceil(item['duration_s']/60*resolved['cap_per_min'])
                assert cap is None or len(times)<=cap
                assert abs(float(utility[idx].sum())-witness['objective'])<=1e-9
                if spec['family']=='frozen_joint75':np.testing.assert_array_equal(times,model.expected[spec['base_objective'],vid]);control_keys.append(key)
                if key in wanted:
                    gap=abs(optimum(anchors,utility,resolved['spacing_s'],cap)-float(utility[idx].sum()));assert gap<=1e-9
                    maximum=max(maximum,gap);baseline_optima+=1
            if key in wanted:saved[key]=times
    assert allkeys==set(itertools.product(configs,items)) and len(allkeys)==28288 and len(control_keys)==64
    assert set(saved)==wanted and global_optima+baseline_optima==len(wanted)
    for r in rows:
        pred=saved[r['config_id'],r['video_id']];truth=items[r['video_id']]['boundaries'];graph=nx.Graph()
        for i,t in enumerate(pred):
            for j,g in enumerate(truth):
                if abs(t-g['time_s'])<=1+1e-9:graph.add_edge(('p',i),('g',j))
        tp=len(nx.max_weight_matching(graph,maxcardinality=True));assert (tp,len(pred)-tp,len(truth)-tp)==tuple(int(float(r[k])) for k in ['tp','fp','fn'])
        expected=dict(precision=tp/len(pred) if pred else 0.,recall=tp/len(truth),f1=2*tp/(len(pred)+len(truth)),n_pred=len(pred),n_ref=len(truth))
        assert all(math.isclose(v,float(r[k]),abs_tol=1e-10,rel_tol=1e-10) for k,v in expected.items())
    before=HERE/'runs'/cfg['frozen_policy_run'];old={(r['objective'],r['video_id']):r for r in read(before/'crossfit_per_video_scores.csv')};metric_checks=0
    for r in read(folder/'per_video_scores.csv'):
        spec=configs[r['config_id']]
        if spec['family']!='frozen_joint75':continue
        previous=old[spec['base_objective'],r['video_id']]
        for k,v in previous.items():
            if k not in ['objective','config_id','video_id','source_group']:assert math.isclose(float(r[k]),float(v),abs_tol=1e-10,rel_tol=1e-10)
        metric_checks+=1
    assert metric_checks==64 and all(sha(ROOT/r['label'])==r['label_sha256'] for r in items.values())
    dump(folder/'inherited_control_validation.json',dict(status='passed',selected_arrays_exact=64,validation_metric_rows_exact=64,source_run=cfg['frozen_policy_run'],source_hashes=model.receipt['frozen_source_hashes'],paid_calls=0))
    proof=dict(status='passed',predictions_checked=28288,selected_boundary_rows_checked=896,family_boundary_rows_checked=832,selected_unique_utility_optima_checked=len(wanted),selected_global_graph_optima_checked=global_optima,selected_baseline_DAG_optima_checked=baseline_optima,maximum_utility_gap=maximum,control_arrays_exact=64,control_metric_rows_exact=64,predictions_with_negative_utility_cuts=negative_cut_predictions,
        input_hashes={n:sha(folder/n) for n in ['protocol.json','validation.json','configurations.json','predictions.jsonl.gz','crossfit_per_video_scores.csv','family_conditions/crossfit_per_video_scores.csv','per_video_scores.csv','interval_energy_validation.json','independent_energy_cache_manifest.json']},verifier_sha256=sha(Path(__file__)),independent_graph_source_sha256=sha(HERE/'independent_segment_costs.py'),
        scope='All28288heldout constraints and path-energy witnesses checked against independently rebuilt costs. All896selected rows use independent cardinality/scalar metrics;selected unique global optima use NetworkX Bellman-Ford on a separate DAG,baseline controls use independent last-node/count optimizer. Nonpositive per-cut utility is legal only for global paths. Interval matching/semantic review remain separate.',paid_calls=0)
    dump(target,proof);print(json.dumps({k:v for k,v in proof.items() if k not in ['input_hashes','scope']}),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('run');main(p.parse_args().run)
