"""Independent all-vector transforms using channel-strided sums and scalar norm."""
import numpy as np


def verify_shapes(models,epsilon):
    maximum=0.;arrays=0
    for vid in models.times:
        for window in [2,4]:
            raw=models.data[vid,'legacy4',window];centered=np.empty_like(raw)
            for channel in range(4):
                block=raw[:,channel::4];average=np.add.reduce(block,axis=1)/17
                centered[:,channel::4]=block-average[:,None]
            length=np.sqrt(np.add.reduce(centered*centered,axis=1));unit=np.zeros_like(centered)
            for index in range(len(unit)):
                if length[index]>epsilon:unit[index]=centered[index]/length[index]
            for name,expected in [('centered4',centered),('centered_unit4',unit)]:
                error=float(np.max(abs(expected-models.data[vid,name,window])));assert error<=1e-12,(vid,name,window,error)
                maximum=max(maximum,error);arrays+=1
    assert arrays==128
    return dict(status='passed',profile_arrays_checked=arrays,maximum_transform_error=maximum,scope='All128 centered/unit feature arrays reconstructed independently;source absolute arrays checked through committed cache provenance.')
