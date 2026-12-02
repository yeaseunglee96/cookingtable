"""Replay exact integer certificates and bipartite union bounds without oracle solver reuse."""
from fractions import Fraction
import csv
import json
import networkx as nx
from search import HERE,sha,dump


def main():
    folder=HERE/'diagnostics/20261020_hybrid_feasibility_v1';target=folder/'publication_validation.json';assert not target.exists()
    read=lambda p:json.loads(p.read_text(encoding='utf-8'))
    receipt=read(folder/'receipt.json');assert receipt['status']=='passed'
    assert all(sha(HERE/n)==h for n,h in receipt['source_hashes'].items())
    assert all(sha(folder/n)==h for n,h in receipt['outputs'].items())
    current=HERE/'runs/20261020_wave53_reciprocal_profiles32';assert sha(current/'publication_validation.json')==receipt['source_publication_sha256']
    for method,hashes in receipt['input_hashes'].items():
        root=HERE/'runs/20261020_wave42_joint_profiles32/j' if method=='old' else current/'family_conditions'
        assert all(sha(root/n)==h for n,h in hashes.items())
    routes=read(folder/'routing_certificates.json');unions=read(folder/'union_matching_witnesses.json')
    with (folder/'summary.csv').open(encoding='utf-8-sig',newline='') as stream:rows=list(csv.DictReader(stream))
    assert len(rows)==3 and set(routes)==set(unions)=={r['expert_set'] for r in rows}
    routing_rows=0;union_rows=0
    for row in rows:
        name=row['expert_set'];route=routes[name];value=Fraction(route['fraction_numerator'],route['fraction_denominator'])
        assert route['integer_residual']==0 and route['fractional_history'][-1]['integer_residual']==0
        for label in ['fractional_witness','count_dp_witness']:
            witness=route[label];assert len(witness)==32 and len({r['video_id'] for r in witness})==32
            tp=sum(r['tp'] for r in witness);pred=sum(r['n_pred'] for r in witness);refs=sum(r['n_ref'] for r in witness)
            assert refs==419 and Fraction(2*tp,pred+refs)==value
            assert all(r['method'] in route['methods'] and 0<=r['tp']<=min(r['n_pred'],r['n_ref']) for r in witness)
            routing_rows+=32
        frontier=route['count_dp_final_frontier'];assert max(Fraction(2*r['tp'],r['n_pred']+419) for r in frontier)==value
        assert abs(float(row['hard_routing_oracle_f1'])-float(value))<=1e-15
        union=unions[name];tp=positions=0
        for w in union['witnesses']:
            times=w['candidate_times'];truth=w['reference_times'];pairs=w['matching_indices']
            assert times==sorted(set(times))
            assert len({p for p,g in pairs})==len({g for p,g in pairs})==len(pairs)
            assert all(abs(times[p]-truth[g])<=1+1e-9 for p,g in pairs)
            graph=nx.Graph();left={('p',i) for i in range(len(times))};graph.add_nodes_from(left)
            for p,t in enumerate(times):
                for g,ref in enumerate(truth):
                    if abs(t-ref)<=1+1e-9:graph.add_edge(('p',p),('g',g))
            matched=nx.algorithms.bipartite.matching.hopcroft_karp_matching(graph,top_nodes=left)
            assert len(matched)//2==len(pairs)
            tp+=len(pairs);positions+=len(times);union_rows+=1
        assert tp==union['maximum_tp']==int(row['union_maximum_tp']) and positions==int(row['union_positions'])
        assert abs(2*tp/(tp+419)-float(row['prune_only_oracle_f1']))<=1e-15
        assert (40*tp>=17*(tp+419))==(row['prune_only_can_reach_85pct']=='True')
    assert routing_rows==192 and union_rows==96
    dump(target,dict(status='passed',verifier_sha256=sha(HERE/'validate_hybrid_feasibility.py'),
        source_receipt_sha256=sha(folder/'receipt.json'),output_hashes=receipt['outputs'],routing_witness_rows_checked=192,union_video_graphs_checked=96,
        independent_matching='Bipartite Hopcroft-Karp versus original Edmonds and sorted1Dgreedy',
        model_calls=0,paid_calls=0,completed_detector_benchmark=False,scope='GT-assisted feasibility certificates only;does not establish a usable85pct detector or extend bounds to new outputs.'))
    print(dict(status='passed',routing_rows=192,union_graphs=96))


if __name__=='__main__':main()
