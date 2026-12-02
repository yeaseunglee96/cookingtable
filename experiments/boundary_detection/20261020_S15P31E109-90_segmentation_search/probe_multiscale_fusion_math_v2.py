"""Independent scalar arithmetic/order-statistic checks of fixed fusion math."""
import json
import statistics
from pathlib import Path
import subprocess
import numpy as np
from multiscale_score_fusion import fuse_aligned,channel_keys,RAW_VIEWS,FORMS,OPERATORS
from search import HERE,ROOT,sha,dump


def main():
    out=HERE/'diagnostics/20261021_multiscale_fusion_math_v2';assert not out.exists()
    names=['multiscale_score_fusion.py','probe_multiscale_fusion_math_v2.py','MULTISCALE_SCORE_FUSION_PROTOCOL.md']
    for n in names:
        relative=(HERE/n).relative_to(ROOT).as_posix()
        assert subprocess.check_output(['git','rev-parse','HEAD:'+relative],cwd=ROOT).strip()==subprocess.check_output(['git','hash-object',relative],cwd=ROOT).strip()
    rng=np.random.default_rng(90);checks=[];maximum_error=0.
    for raw in RAW_VIEWS:
        for form in FORMS:
            keys=channel_keys(raw,form);assert len(keys)==(6 if form=='both' else 3) and len(set(keys))==len(keys)
            x=rng.random((len(keys),257));x[:,0]=.5;x[:,1]=0.;x[:,2]=1.;x[:,3]=np.arange(len(keys))%2
            for operator in OPERATORS:
                actual=fuse_aligned(x,operator)
                fn={'mean':statistics.fmean,'median':statistics.median,'maximum':max}[operator]
                expected=np.array([fn([float(x[i,j]) for i in range(len(keys))]) for j in range(x.shape[1])])
                error=float(abs(actual-expected).max());assert error<=np.finfo(float).eps*len(keys);maximum_error=max(maximum_error,error)
                np.testing.assert_allclose(fuse_aligned(x[::-1],operator),actual,rtol=0,atol=np.finfo(float).eps*len(keys))
                assert np.all(actual>=x.min(axis=0)-np.finfo(float).eps*len(keys)) and np.all(actual<=x.max(axis=0)+np.finfo(float).eps*len(keys))
                assert actual[0]==.5 and actual[1]==0 and actual[2]==1
                checks.append(dict(raw_view=raw,form=form,operator=operator,channels=len(keys),coordinates=257,maximum_error=error))
    failures=0
    for bad in [np.zeros((2,5)),np.zeros((3,0)),np.full((3,4),np.nan),np.full((3,4),np.inf),np.full((3,4),1.1),np.full((3,4),-.1)]:
        try:fuse_aligned(bad,'mean')
        except AssertionError:failures+=1
        else:raise AssertionError('Invalid fusion input accepted')
    assert failures==6 and len(checks)==18
    out.mkdir();dump(out/'checks.json',checks)
    dump(out/'receipt.json',dict(status='passed_synthetic_fusion_math_only',source_hashes={n:sha(HERE/n) for n in names},execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),fused_arrays=18,coordinates=4626,invalid_inputs_rejected=6,maximum_scalar_error=maximum_error,output_hashes={'checks.json':sha(out/'checks.json')},real_cached_scores_checked=False,detector_benchmark_run=False,new_encoder_forwards=0,new_trainable_heads=0,paid_calls=0))
    print(json.dumps(dict(status='passed_synthetic_fusion_math_only',arrays=18,coordinates=4626,maximum_error=maximum_error)),flush=True)


if __name__=='__main__':main()
