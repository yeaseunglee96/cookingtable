"""Unfitted signed local time-bin contrasts from frozen piecewise-constant features."""
import numpy as np


def extended_integral(moments, points):
    points=np.asarray(points,float)
    assert points.ndim==1 and np.isfinite(points).all()
    result,_=moments.at(np.clip(points,0,moments.duration))
    return (result + np.minimum(points,0)[:,None]*moments.values[0]
            + np.maximum(points-moments.duration,0)[:,None]*moments.values[-1])


def temporal_bins(moments, centers, half_width):
    """Three equal time bins over[t-w,t+w],locally centered;no label input."""
    centers=np.asarray(centers,float)
    assert centers.ndim==1 and len(centers)>0 and np.isfinite(centers).all()
    assert np.all((centers>=0)&(centers<=moments.duration))
    assert np.isfinite(half_width) and half_width>0
    edges=centers[:,None]+half_width*np.array([-1.,-1/3,1/3,1.])
    sums=extended_integral(moments,edges.ravel()).reshape(len(centers),4,-1)
    means=np.diff(sums,axis=1)/(2*half_width/3)
    contrasts=(means-means.mean(axis=1,keepdims=True))/np.sqrt(3)
    result=contrasts.reshape(len(centers),-1)
    assert np.isfinite(result).all()
    return result
