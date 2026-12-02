"""Exact piecewise-constant frozen-feature moments and fixed interval energies."""
import numpy as np


class FeatureMoments:
    def __init__(self,times,values,duration):
        times=np.asarray(times,float);x=np.asarray(values,float)
        assert times.ndim==1 and x.ndim==2 and len(times)==len(x) and len(times)>=2
        assert np.isfinite(x).all() and np.isfinite(times).all() and times[0]==0 and np.all(np.diff(times)>0)
        assert np.isfinite(duration) and duration>times[-1]
        self.edges=np.r_[times,float(duration)];weights=np.diff(self.edges)
        center=np.sum(weights[:,None]*x,axis=0)/duration
        variance=float(np.sum(weights[:,None]*(x-center)**2)/duration)
        scale=np.sqrt(variance) if variance>1e-12 else 1.
        self.values=(x-center)/scale
        self.duration=float(duration);self.center=center;self.variance=variance;self.scale=float(scale)
        self.first=np.vstack([np.zeros(x.shape[1]),np.cumsum(weights[:,None]*self.values,axis=0)])
        self.second=np.r_[0,np.cumsum(weights*np.sum(self.values**2,axis=1))]

    def at(self,points):
        t=np.asarray(points,float);assert t.ndim==1 and np.isfinite(t).all() and np.all((t>=0)&(t<=self.duration))
        j=np.minimum(np.searchsorted(self.edges,t,side='right')-1,len(self.values)-1)
        dt=t-self.edges[j]
        return self.first[j]+dt[:,None]*self.values[j],self.second[j]+dt*np.sum(self.values[j]**2,axis=1)

    def spans(self,starts,ends):
        starts=np.asarray(starts,float);ends=np.asarray(ends,float);assert starts.shape==ends.shape and np.all(ends>starts)
        a,b=self.at(starts);c,d=self.at(ends)
        return c-a,d-b,ends-starts


def interval_energies(moments,edges,centroids=None,durations=None,duration_weight=0.,block=512):
    """Dense upper-triangle DAG costs in feature-energy minutes;no labels in query."""
    edges=np.asarray(edges,float);assert edges.ndim==1 and edges[0]==0 and edges[-1]==moments.duration and np.all(np.diff(edges)>0)
    assert np.isfinite(duration_weight) and duration_weight>=0 and isinstance(block,int) and block>0
    if centroids is not None:
        c=np.asarray(centroids,float);lengths=np.asarray(durations,float)
        assert c.ndim==2 and c.shape[1]==moments.values.shape[1] and len(c) and lengths.shape==(len(c),)
        assert np.isfinite(c).all() and np.isfinite(lengths).all() and np.all(lengths>0)
        norms=np.sum(c*c,axis=1)
    else:assert durations is None and duration_weight==0
    first,second=moments.at(edges);ii,jj=np.triu_indices(len(edges),1)
    result=np.full((len(edges),len(edges)),np.inf)
    for start in range(0,len(ii),block):
        i=ii[start:start+block];j=jj[start:start+block];s=first[j]-first[i];q=second[j]-second[i];d=edges[j]-edges[i]
        if centroids is None:energy=q-np.sum(s*s,axis=1)/d
        else:
            cost=q[:,None]-2*s@c.T+d[:,None]*norms[None,:]
            if duration_weight:cost+=duration_weight*d[:,None]*np.log(d[:,None]/lengths[None,:])**2
            energy=np.min(cost,axis=1)
        assert np.min(energy)>=-1e-7,'Energy cancellation exceeds numerical tolerance'
        result[i,j]=np.maximum(energy,0)/60
    return result
