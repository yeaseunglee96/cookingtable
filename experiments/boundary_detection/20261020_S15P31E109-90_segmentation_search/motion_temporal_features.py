"""Exact-time motion profiles and contrasts;fixed unfitted sampling convention."""
import numpy as np
from motion_boundary_features import feature_views
from segment_template_energy import FeatureMoments
from temporal_bin_features import temporal_bins,extended_integral

VIEWS=['hof_contrast','hof_profile','mbh_contrast','mbh_profile','joint_contrast','joint_profile']
WINDOWS=[.5,1,2]


def view_spec(view):
    assert view in VIEWS
    return tuple(view.split('_'))


def load_moments(path,duration):
    with np.load(path) as a:
        assert set(a.files)=={'times','motion'}
        times=a['times'];motion=a['motion']
    assert times.dtype==np.float64 and motion.dtype==np.float32
    assert motion.shape==(len(times),16,25) and duration>times[-1]
    np.testing.assert_array_equal(times,np.arange(len(times),dtype=float)/4)
    views=feature_views(motion)
    return {key:FeatureMoments(times,views['positioned_'+key].astype(float),duration) for key in ['hof','mbh','joint']}


def descriptor(moments,centers,half_width,mode):
    assert mode in ['contrast','profile']
    if mode=='contrast':return temporal_bins(moments,centers,half_width)
    centers=np.asarray(centers,float)
    assert centers.ndim==1 and len(centers)>0 and np.isfinite(centers).all()
    assert np.all((centers>=0)&(centers<=moments.duration)) and np.isfinite(half_width) and half_width>0
    edges=centers[:,None]+half_width*np.asarray([-1.,-1/3,1/3,1.])
    integrals=extended_integral(moments,edges.ravel()).reshape(len(centers),4,-1)
    means=np.diff(integrals,axis=1)/(2*half_width/3)
    result=means.reshape(len(centers),-1)/np.sqrt(3)
    assert np.isfinite(result).all()
    return result
