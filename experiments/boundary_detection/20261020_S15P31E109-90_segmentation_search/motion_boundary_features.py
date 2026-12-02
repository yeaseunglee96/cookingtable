"""Fixed HOF/MBH cell descriptors from classical flow;no learned parameters."""
import cv2
import numpy as np

GRID=4
BINS=8
FPS=4
ACTIVE_DISPLACEMENT=.25


def orientation_hist(vectors,weights=None):
    vectors=np.asarray(vectors,np.float64)
    assert vectors.ndim==3 and vectors.shape[2]==2 and np.isfinite(vectors).all()
    h,w=vectors.shape[:2];assert h>=8 and w>=8 and h%GRID==w%GRID==0
    magnitude=np.linalg.norm(vectors,axis=2)
    if weights is not None:
        weights=np.asarray(weights,float);assert weights.shape==(h,w) and np.isfinite(weights).all() and np.all(weights>=0)
        magnitude=magnitude*weights
    position=(np.arctan2(vectors[:,:,1],vectors[:,:,0])%(2*np.pi))*(BINS/(2*np.pi))
    lower=np.floor(position).astype(int);fraction=position-lower
    yy,xx=np.mgrid[:h,:w];cells=(yy//(h//GRID))*GRID+xx//(w//GRID)
    first=np.bincount((cells*BINS+lower%BINS).ravel(),weights=(magnitude*(1-fraction)).ravel(),minlength=GRID*GRID*BINS)
    second=np.bincount((cells*BINS+(lower+1)%BINS).ravel(),weights=(magnitude*fraction).ravel(),minlength=GRID*GRID*BINS)
    return (first+second).reshape(GRID*GRID,BINS)/((h//GRID)*(w//GRID))


def describe(flow):
    flow=np.asarray(flow,np.float64)
    assert flow.ndim==3 and flow.shape[2]==2 and np.isfinite(flow).all()
    h,w=flow.shape[:2];assert h>=8 and w>=8 and h%GRID==w%GRID==0
    residual=flow-np.median(flow.reshape(-1,2),axis=0)
    active=np.linalg.norm(residual,axis=2)>ACTIVE_DISPLACEMENT
    hof=orientation_hist(residual*FPS,active)
    fraction=active.reshape(GRID,h//GRID,GRID,w//GRID).transpose(0,2,1,3).mean(axis=(2,3)).reshape(GRID*GRID,1)
    mbh=[]
    for channel in range(2):
        source=np.ascontiguousarray(residual[:,:,channel])
        dx=cv2.Sobel(source,cv2.CV_64F,1,0,ksize=3,scale=1/8,borderType=cv2.BORDER_REFLECT_101)
        dy=cv2.Sobel(source,cv2.CV_64F,0,1,ksize=3,scale=1/8,borderType=cv2.BORDER_REFLECT_101)
        mbh.append(orientation_hist(np.stack([dx,dy],axis=-1)*FPS))
    result=np.concatenate([hof,fraction,*mbh],axis=1)
    assert result.shape==(16,25) and np.isfinite(result).all() and np.all(result>=0)
    return result


def feature_views(motion):
    x=np.asarray(motion);assert x.ndim==3 and x.shape[1:]==(16,25) and np.isfinite(x).all() and np.all(x>=0)
    n=len(x)
    return dict(positioned_hof=x[:,:,:9].reshape(n,144),positioned_mbh=x[:,:,9:].reshape(n,256),positioned_joint=x.reshape(n,400))
