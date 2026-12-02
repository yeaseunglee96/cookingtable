"""Independent variance-plus-direct-cdist decomposition of interval residuals."""
import numpy as np
from scipy.spatial.distance import cdist
import networkx as nx


def costs(moments,edges,family,centroids=None,durations=None,pairs=None):
    x=moments.values;cells=moments.edges;edges=np.asarray(edges,float);weights=np.diff(cells)
    # Rebuild integrals instead of calling the production moment lookup/kernel.
    s=np.concatenate([np.zeros((1,x.shape[1])),np.cumsum(weights[:,None]*x,axis=0)])
    q=np.concatenate([[0.],np.cumsum(weights*np.einsum('ij,ij->i',x,x))])
    def at(t):
        t=np.asarray(t);idx=np.minimum(np.searchsorted(cells,t,side='right')-1,len(x)-1);dt=t-cells[idx]
        return s[idx]+dt[:,None]*x[idx],q[idx]+dt*np.einsum('ij,ij->i',x[idx],x[idx])
    i,j=np.triu_indices(len(edges),1) if pairs is None else (np.asarray([p[0] for p in pairs]),np.asarray([p[1] for p in pairs]))
    assert np.all(j>i)
    start_sum,start_sq=at(edges[i]);end_sum,end_sq=at(edges[j]);d=edges[j]-edges[i];half='halves' in family
    if half:
        mid_sum,mid_sq=at((edges[i]+edges[j])/2);integrals=[mid_sum-start_sum,end_sum-mid_sum];squares=[mid_sq-start_sq,end_sq-mid_sq];lengths=[d/2,d/2]
    else:integrals=[end_sum-start_sum];squares=[end_sq-start_sq];lengths=[d]
    means=[a/b[:,None] for a,b in zip(integrals,lengths)]
    intrinsic=sum(a-np.einsum('ij,ij->i',b,b)/c for a,b,c in zip(squares,integrals,lengths))
    assert intrinsic.min()>=-1e-7;intrinsic=np.maximum(intrinsic,0)
    result=intrinsic.copy()
    if family.startswith('reference_'):
        alpha={'0':0.,'025':.25,'1':1.}[family.rsplit('_a',1)[1]];c=np.asarray(centroids);duration=np.asarray(durations)
        assert len(c)==len(duration) and len(c)>0
        if not half:c=c[:,None,:]
        for lo in range(0,len(d),128):
            hi=min(len(d),lo+128);distance=sum(lengths[k][lo:hi,None]*cdist(mu[lo:hi],c[:,k,:],metric='sqeuclidean') for k,mu in enumerate(means))
            if alpha:distance+=alpha*d[lo:hi,None]*np.log(d[lo:hi,None]/duration[None,:])**2
            result[lo:hi]+=distance.min(axis=1)
    else:assert family in ['query_whole','query_halves'] and centroids is None
    result=result/60
    if pairs is not None:return result
    matrix=np.full((len(edges),len(edges)),np.inf);matrix[i,j]=result;return matrix


def shortest_path_objective(edges,utility,energy,weight,spacing):
    n=len(edges);graph=nx.DiGraph();graph.add_nodes_from(range(n))
    for j in range(1,n):
        reward=0. if j==n-1 else float(utility[j-1])
        for i in range(j):
            if i>0 and j<n-1 and edges[j]-edges[i]<spacing-1e-9:continue
            graph.add_edge(i,j,weight=weight*float(energy[i,j])-reward)
    length=nx.bellman_ford_path_length(graph,0,n-1,weight='weight')
    return -float(length)
