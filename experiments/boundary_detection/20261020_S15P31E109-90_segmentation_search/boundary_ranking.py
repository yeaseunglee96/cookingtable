"""Threshold-grouped,one-to-one boundary ranking diagnostic on fixed candidates."""
from collections import defaultdict
import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import maximum_bipartite_matching


def ranking_curve(records,truth,independent=False):
    total=sum(len(times) for times in truth.values());assert total>0
    groups=defaultdict(list)
    for row in records:
        assert row['video_id'] in truth and np.isfinite(row['score']) and np.isfinite(row['time_s'])
        groups[float(row['score'])].append(row)
    active=defaultdict(list);counts=defaultdict(int);curve=[];predicted=0
    for score in sorted(groups,reverse=True):
        changed=set()
        for row in groups[score]:
            vid=row['video_id'];active[vid].append(float(row['time_s']));changed.add(vid);predicted+=1
        for vid in changed:
            refs=np.asarray(truth[vid],float);pred=np.asarray(active[vid],float)
            mask=abs(refs[:,None]-pred[None,:])<=1+1e-9
            if independent:
                import networkx as nx
                graph=nx.Graph();left=[('gt',j) for j in range(len(refs))];graph.add_nodes_from(left,bipartite=0)
                graph.add_nodes_from([('pred',j) for j in range(len(pred))],bipartite=1)
                for i,j in zip(*np.nonzero(mask)):graph.add_edge(('gt',int(i)),('pred',int(j)))
                match=nx.algorithms.bipartite.maximum_matching(graph,top_nodes=set(left))
                counts[vid]=sum(node in match for node in left)
            else:
                matched=maximum_bipartite_matching(csr_matrix(mask),perm_type='column')
                counts[vid]=int(np.count_nonzero(matched>=0))
        tp=sum(counts.values())
        curve.append(dict(threshold=score,tp=tp,fp=predicted-tp,fn=total-tp,n_pred=predicted,n_ref=total,precision=tp/predicted,recall=tp/total))
    if not curve:return [],0.
    envelope=np.maximum.accumulate([row['precision'] for row in curve][::-1])[::-1]
    previous=0.;ap=0.
    for row,p in zip(curve,envelope):
        assert row['recall']>=previous
        ap+=(row['recall']-previous)*p;previous=row['recall'];row['precision_envelope']=float(p)
    return curve,float(ap)
