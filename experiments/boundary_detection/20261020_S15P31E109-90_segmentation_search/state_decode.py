"""Exact Potts dynamic program with minimum dwell; numeric decoding, no weights."""
import numpy as np


def decode(emissions,penalty,min_frames=1):
    n,k=emissions.shape;d=max(1,int(min_frames));assert n>=d and k>=2
    dp=np.full((k,d),-np.inf);dp[:,0]=emissions[0]
    states=np.zeros((n,k,d),np.int16);phases=np.zeros((n,k,d),np.int16);idx=np.arange(k)
    for t in range(1,n):
        mature=dp[:,-1];order=np.argsort(-mature,kind='stable');other=np.where(idx==order[0],order[1],order[0])
        new=np.full_like(dp,-np.inf);new[:,0]=mature[other]-penalty+emissions[t];states[t,:,0]=other;phases[t,:,0]=d-1
        if d>1:
            new[:,1:]=dp[:,:-1]+emissions[t,:,None];states[t,:,1:]=idx[:,None];phases[t,:,1:]=np.arange(d-1)
        stay=mature+emissions[t];keep=stay>=new[:,-1];new[keep,-1]=stay[keep];states[t,keep,-1]=idx[keep];phases[t,keep,-1]=d-1
        dp=new
    state=int(np.argmax(dp[:,-1]));phase=d-1;result=np.empty(n,np.int16)
    for t in range(n-1,-1,-1):
        result[t]=state
        if t:state,phase=int(states[t,state,phase]),int(phases[t,state,phase])
    return result
