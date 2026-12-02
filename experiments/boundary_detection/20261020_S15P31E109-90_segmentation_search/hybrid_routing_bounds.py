"""Exact GT-assisted hard-routing bounds;not prospective routing rules."""
from fractions import Fraction


def checked(videos):
    assert videos and all(video for video in videos)
    for video in videos:
        assert len({r['n_ref'] for r in video.values()})==1
        for r in video.values():
            assert all(isinstance(r[k],int) for k in ['tp','n_pred','n_ref'])
            assert r['n_ref']>0 and 0<=r['tp']<=min(r['n_pred'],r['n_ref'])
    return sum(next(iter(v.values()))['n_ref'] for v in videos)


def fractional_route(videos):
    refs=checked(videos);value=Fraction(0);history=[]
    for _ in range(10000):
        chosen=[max((2*r['tp']*value.denominator-value.numerator*(r['n_pred']+r['n_ref']),name)
                    for name,r in video.items())[1] for video in videos]
        tp=sum(video[name]['tp'] for video,name in zip(videos,chosen))
        pred=sum(video[name]['n_pred'] for video,name in zip(videos,chosen))
        ratio=Fraction(2*tp,pred+refs)
        residual=sum(max(2*r['tp']*value.denominator-value.numerator*(r['n_pred']+r['n_ref']) for r in video.values()) for video in videos)
        history.append(dict(numerator=value.numerator,denominator=value.denominator,tp=tp,n_pred=pred,integer_residual=residual))
        assert ratio>=value
        if ratio==value:
            assert residual==0
            return dict(f1=ratio,tp=tp,n_pred=pred,n_ref=refs,choices=chosen,history=history)
        value=ratio
    raise AssertionError('Finite fractional optimization did not converge')


def count_dp_route(videos):
    refs=checked(videos);states={0:(0,())};state_counts=[]
    for video in videos:
        updated={}
        for count,(tp,path) in states.items():
            for name,r in sorted(video.items()):
                total=count+r['n_pred'];candidate=(tp+r['tp'],path+(name,))
                if total not in updated or candidate>updated[total]:updated[total]=candidate
        states=updated;state_counts.append(len(states))
    ratio,count,tp,path=max((Fraction(2*tp,count+refs),count,tp,path) for count,(tp,path) in states.items())
    return dict(f1=ratio,tp=tp,n_pred=count,n_ref=refs,choices=list(path),state_counts=state_counts,
                frontier=[dict(n_pred=n,tp=tp) for n,(tp,_) in sorted(states.items())])
