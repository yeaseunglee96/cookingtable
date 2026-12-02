"""Perfect assignment optimality via absence of negative alternating cycles."""
import numpy as np


def minimum_cycle_diagonal(cost,assignment):
    c=np.asarray(cost,dtype=np.float64);p=np.asarray(assignment,dtype=int);n,k,_=c.shape
    assert c.shape==(n,k,k) and p.shape==(n,k)
    assert np.array_equal(np.sort(p,axis=1),np.broadcast_to(np.arange(k),(n,k)))
    own=c[np.arange(n)[:,None],np.arange(k)[None,:],p]
    distance=np.take_along_axis(c,p[:,None,:],axis=2)-own[:,:,None]
    for pivot in range(k):distance=np.minimum(distance,distance[:,:,pivot,None]+distance[:,None,pivot,:])
    return np.diagonal(distance,axis1=1,axis2=2).min(axis=1)
