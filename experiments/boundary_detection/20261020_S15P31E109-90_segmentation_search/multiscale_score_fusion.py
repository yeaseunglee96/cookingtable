"""Fixed, unfitted fusion of aligned cached boundary cues; no query labels."""
import numpy as np

WINDOWS=(.5,1.,2.)
OPERATORS=('mean','median','maximum')
RAW_VIEWS=('paired','content')
FORMS=('contrast','profile','both')


def channel_keys(raw_view,form):
    assert raw_view in RAW_VIEWS and form in FORMS
    modes=('contrast','profile') if form=='both' else (form,)
    return tuple((raw_view+'_'+mode,width) for mode in modes for width in WINDOWS)


def fuse_aligned(curves,operator):
    assert operator in OPERATORS
    values=np.asarray(curves,dtype=np.float64)
    assert values.ndim==2 and values.shape[0] in (3,6) and values.shape[1]>0
    assert np.isfinite(values).all() and np.all((values>=0)&(values<=1))
    if operator=='mean':result=np.mean(values,axis=0)
    elif operator=='median':result=np.median(values,axis=0)
    else:result=np.max(values,axis=0)
    assert result.shape==(values.shape[1],) and np.isfinite(result).all()
    return result
