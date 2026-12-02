"""Independent segmental-prefix optimum;producer uses mature-phase state DP."""
import numpy as np


def optimum(emissions,penalty,dwell):
    x=np.asarray(emissions,dtype=np.float64);n,k=x.shape;assert n>=dwell and k>=2
    prefix=np.vstack([np.zeros(k),np.cumsum(x,axis=0)]);dp=np.full((n+1,k),-np.inf);best=np.zeros(k)
    for t in range(dwell,n+1):
        start=t-dwell
        if start>=dwell:
            previous=dp[start];winner=int(np.argmax(previous));runner=float(np.max(np.delete(previous,winner)))
            other=np.full(k,previous[winner]);other[winner]=runner
            best=np.maximum(best,other-penalty-prefix[start])
        dp[t]=prefix[t]+best
    return float(np.max(dp[n]))
