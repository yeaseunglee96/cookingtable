"""Independently reconstruct all joint blocks without producer concatenation."""
import math
import numpy as np


def verify_vectors(models):
    maximum=0.;arrays=0
    for vid in models.times:
        for window in [2,4]:
            activity=models.data[vid,'legacy4',window];content=models.data[vid,'assignment4',window]
            for name,weight in models.weights.items():
                expected=np.empty((len(activity),136),np.float64)
                for channel in range(68):
                    expected[:,channel]=math.sqrt(1-weight)*activity[:,channel]
                    expected[:,channel+68]=math.sqrt(weight)*content[:,channel]
                error=float(np.max(abs(expected-models.data[vid,name,window])));assert error<=1e-12;maximum=max(maximum,error);arrays+=1
    assert arrays==192
    return dict(status='passed',joint_arrays_reconstructed=arrays,maximum_transform_error=maximum,scope='All192 joint coordinate arrays reconstructed independently;source68-dimensional inputs retained by hashes,not re-derived.')
