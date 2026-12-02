"""Two ordered temporal halves:distinguish progression beyond whole-span occupancy."""
import numpy as np


def ordered_banks(inputs):
    result={}
    for (fold,vid),bank in inputs.banks.items():
        assert inputs.folds[vid]!=fold
        starts=np.asarray(bank['starts']);ends=np.asarray(bank['ends']);middle=(starts+ends)/2
        first,_,d1=inputs.moments[vid].spans(starts,middle);second,_,d2=inputs.moments[vid].spans(middle,ends)
        result[fold,vid]=np.stack([first/d1[:,None],second/d2[:,None]],axis=1)
    return result


def prototypes(inputs,banks,fold,query):
    centers=[];lengths=[]
    for ref in inputs.references[fold,query]:
        assert inputs.folds[ref]!=fold and inputs.groups[ref]!=inputs.groups[query]
        centers.append(banks[fold,ref]);lengths.append(inputs.banks[fold,ref]['durations'])
    assert centers
    return np.concatenate(centers),np.concatenate(lengths)


def energies(moments,edges,centroids=None,durations=None,duration_weight=0.,block=256):
    edges=np.asarray(edges,float);assert edges.ndim==1 and edges[0]==0 and edges[-1]==moments.duration and np.all(np.diff(edges)>0)
    assert duration_weight>=0 and np.isfinite(duration_weight) and isinstance(block,int) and block>0
    if centroids is not None:
        c=np.asarray(centroids,float);lengths=np.asarray(durations,float)
        assert c.ndim==3 and c.shape[1:]==(2,moments.values.shape[1]) and len(c) and lengths.shape==(len(c),)
        assert np.isfinite(c).all() and np.isfinite(lengths).all() and np.all(lengths>0)
        norms=np.sum(c*c,axis=(1,2))
    else:assert durations is None and duration_weight==0
    first,second=moments.at(edges);ii,jj=np.triu_indices(len(edges),1);result=np.full((len(edges),len(edges)),np.inf)
    for start in range(0,len(ii),block):
        i=ii[start:start+block];j=jj[start:start+block];d=edges[j]-edges[i];mid=(edges[i]+edges[j])/2;middle,square_middle=moments.at(mid)
        s1=middle-first[i];s2=first[j]-middle;q1=square_middle-second[i];q2=second[j]-square_middle
        if centroids is None:cost=q1+q2-2*(np.sum(s1*s1,axis=1)+np.sum(s2*s2,axis=1))/d
        else:
            matrix=(q1+q2)[:,None]-2*s1@c[:,0,:].T-2*s2@c[:,1,:].T+(d/2)[:,None]*norms[None,:]
            if duration_weight:matrix+=duration_weight*d[:,None]*np.log(d[:,None]/lengths[None,:])**2
            cost=np.min(matrix,axis=1)
        assert np.min(cost)>=-1e-7
        result[i,j]=np.maximum(cost,0)/60
    return result
