"""Separate reflected finite differences and triangular orientation integration."""
import numpy as np


def reflected_gradient(values):
    a=np.pad(np.asarray(values,float),((1,1),(1,1)),mode='reflect')
    dx=(a[:-2,2:]+2*a[1:-1,2:]+a[2:,2:]-a[:-2,:-2]-2*a[1:-1,:-2]-a[2:,:-2])/8
    dy=(a[2:,:-2]+2*a[2:,1:-1]+a[2:,2:]-a[:-2,:-2]-2*a[:-2,1:-1]-a[:-2,2:])/8
    return dx,dy


def cell_histogram(vectors,mask=None):
    x=np.asarray(vectors,float);h,w=x.shape[:2];result=[]
    for iy in range(4):
        for ix in range(4):
            tile=x[iy*h//4:(iy+1)*h//4,ix*w//4:(ix+1)*w//4]
            magnitude=np.sqrt(tile[:,:,0]**2+tile[:,:,1]**2)
            if mask is not None:magnitude=magnitude*np.asarray(mask)[iy*h//4:(iy+1)*h//4,ix*w//4:(ix+1)*w//4]
            position=np.mod(np.arctan2(tile[:,:,1],tile[:,:,0])*4/np.pi,8)
            values=[]
            for k in range(8):
                distance=abs(position-k);weight=np.maximum(1-np.minimum(distance,8-distance),0)
                values.append(float(np.sum(magnitude*weight))/magnitude.size)
            result.append(values)
    return np.asarray(result)


def independent_describe(flow):
    x=np.asarray(flow,float);h,w=x.shape[:2]
    # Sort each component explicitly rather than use the production median call.
    ordered=np.sort(x.reshape(-1,2),axis=0);n=len(ordered)
    center=ordered[n//2] if n%2 else (ordered[n//2-1]+ordered[n//2])/2
    x=x-center;speed=np.sqrt(x[:,:,0]**2+x[:,:,1]**2);active=speed>.25
    hof=cell_histogram(x*4,active);fraction=[]
    for iy in range(4):
        for ix in range(4):fraction.append(np.count_nonzero(active[iy*h//4:(iy+1)*h//4,ix*w//4:(ix+1)*w//4])/((h//4)*(w//4)))
    gradients=[]
    for channel in [0,1]:
        dx,dy=reflected_gradient(x[:,:,channel]);gradients.append(cell_histogram(np.stack([dx,dy],axis=2)*4))
    return np.column_stack([hof,np.asarray(fraction),*gradients])
