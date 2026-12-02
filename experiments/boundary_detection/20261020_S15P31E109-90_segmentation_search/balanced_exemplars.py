"""Deterministic class-size balancing of existing training exemplar indices."""
import numpy as np


def midpoint_subset(indices,count):
    indices=np.asarray(indices,dtype=int)
    assert indices.ndim==1 and 1<=count<=len(indices)
    if count==len(indices):return indices.copy()
    positions=np.floor((np.arange(count)+.5)*len(indices)/count).astype(int)
    assert len(np.unique(positions))==count
    return indices[positions]


def select_exemplars(positive,background,balance='all'):
    positive=np.asarray(positive,dtype=int);background=np.asarray(background,dtype=int)
    assert positive.ndim==background.ndim==1 and len(positive)>0 and len(background)>0
    if balance=='all':return positive.copy(),background.copy()
    if balance!='balanced':raise ValueError(balance)
    count=min(len(positive),len(background))
    return midpoint_subset(positive,count),midpoint_subset(background,count)
