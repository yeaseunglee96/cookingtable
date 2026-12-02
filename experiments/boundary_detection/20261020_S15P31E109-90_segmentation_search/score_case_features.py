"""Fixed score-pattern descriptors and reference-only case sampling;no fitted weights."""
import numpy as np


def descriptors(anchors, base_scores, native_times, native_scores, context=False, centered=False):
    anchors=np.asarray(anchors,float);base=np.asarray(base_scores,float)
    times=np.asarray(native_times,float);native=np.asarray(native_scores,float)
    assert anchors.ndim==times.ndim==1 and len(anchors) and len(times)>=2
    assert np.all(np.diff(anchors)>0) and np.all(np.diff(times)>0)
    assert base.shape==(len(anchors),2) and native.shape==(len(times),16)
    assert all(np.isfinite(x).all() for x in [anchors,base,times,native])
    assert np.all((base>=0)&(base<=1)) and np.all((native>=0)&(native<=1))
    offsets=[-1.,0.,1.] if context else [0.]
    blocks=[]
    for offset in offsets:
        cue=np.column_stack([np.interp(anchors+offset,times,native[:,c]) for c in range(16)])
        # Repeat CURRENT base values. Do not invent base scores in long anchor gaps.
        blocks.append(np.column_stack([base,cue]))
    values=np.column_stack(blocks)
    center=np.median(values,axis=0) if centered else np.zeros(values.shape[1])
    values=(values-center)/np.sqrt(values.shape[1])
    assert np.isfinite(values).all()
    return dict(values=values,center=center,native_offsets_s=offsets,dimensions=values.shape[1])


def reference_cases(anchors, boundaries, positive_tol_s=1., negative_margin_s=2., negative_stride_s=2.):
    times=np.asarray(anchors,float);truth=np.asarray(boundaries,float)
    assert times.ndim==truth.ndim==1 and len(times) and len(truth)
    assert np.isfinite(times).all() and np.isfinite(truth).all() and np.all(np.diff(times)>0)
    assert 0<positive_tol_s<negative_margin_s and negative_stride_s>0
    nearest=np.array([int(np.argmin(abs(times-t))) for t in truth],int)
    represented=abs(times[nearest]-truth)<=positive_tol_s+1e-9
    positive=np.unique(nearest[represented])
    targets=np.arange(0,times[-1]+1e-9,negative_stride_s)
    chosen=np.array([int(np.argmin(abs(times-t))) for t in targets],int)
    chosen=chosen[abs(times[chosen]-targets)<=positive_tol_s+1e-9]
    negative=np.unique(chosen)
    negative=negative[(abs(times[negative,None]-truth).min(axis=1)>negative_margin_s+1e-9)]
    assert not set(positive)&set(negative)
    return dict(positive=positive,negative=negative,unrepresented_reference_indices=np.flatnonzero(~represented))
