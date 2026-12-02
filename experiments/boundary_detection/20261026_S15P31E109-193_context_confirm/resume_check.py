"""Interrupt the actual verifier fitter after checkpoint200 and compare resumed400."""
import importlib.util
import argparse
from pathlib import Path
import shutil
import time
import numpy as np
import torch

H=Path(__file__).resolve().parent
s=importlib.util.spec_from_file_location('resume_parent',H/'run.py')
c=importlib.util.module_from_spec(s);s.loader.exec_module(c)


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',required=True);args_cli=ap.parse_args()
    out=H/'runs'/args_cli.run;out.mkdir(exist_ok=False)
    for f in [Path(__file__),H/'run.py',c.p.H/'run.py']:
        shutil.copyfile(f,out/(f.parent.name+'_'+f.name))
    torch.set_num_threads(4)
    torch.use_deterministic_algorithms(True)
    rng=np.random.default_rng(193)
    x=rng.normal(size=(128,8)).astype(np.float32)
    y=(x[:,0]+x[:,1]>.2).astype(np.float32)
    np.savez_compressed(out/'synthetic_inputs.npz',x=x,y=y)
    c.candidate_data=lambda *a:(x.copy(),y.copy(),['synthetic']*len(y),[{'id':'synthetic','positive':int(y.sum()),'candidates':len(y)}])
    cfg={'verifier_steps':400}
    deadline=time.time()+120
    args=([],{},'cheap',1,104)
    full,*_=c.verifier_fit(*args,out/'uninterrupted',cfg,deadline)
    save=torch.save

    class InjectedInterruption(RuntimeError):pass

    def interrupting_save(obj,path,*a,**kw):
        save(obj,path,*a,**kw)
        if Path(path).name=='step0200.pt':
            raise InjectedInterruption('Controlled interruption immediately after durable checkpoint200')
    torch.save=interrupting_save
    try:
        c.verifier_fit(*args,out/'interrupted',cfg,deadline)
        raise AssertionError('Interruption was not injected')
    except InjectedInterruption as e:
        c.dump(out/'interrupted/failure.json',{'status':'INTENTIONALLY_INTERRUPTED','reason':str(e),'step':200})
    finally:
        torch.save=save
    resumed,*_=c.verifier_fit(*args,out/'resumed',cfg,deadline,resume_from=out/'interrupted/step0200.pt')
    a=torch.load(out/'uninterrupted/step0400.pt',weights_only=False,map_location='cpu')
    b=torch.load(out/'resumed/step0400.pt',weights_only=False,map_location='cpu')

    def equal(left,right):
        if isinstance(left,torch.Tensor):return torch.equal(left,right)
        if isinstance(left,np.ndarray):return np.array_equal(left,right)
        if isinstance(left,dict):return left.keys()==right.keys() and all(equal(left[k],right[k]) for k in left)
        if isinstance(left,(tuple,list)):return len(left)==len(right) and all(equal(v,w) for v,w in zip(left,right))
        return left==right

    checks={key:equal(a[key],b[key]) for key in ['state_dict','optimizer','numpy_rng','torch_rng','cuda_rng','mean','std','step']}
    with torch.inference_mode():
        test=torch.from_numpy(rng.normal(size=(31,8)).astype(np.float32)).cuda()
        checks['prediction_bit_exact']=torch.equal(full(test),resumed(test))
    original_data=c.candidate_data
    changed_y=y.copy();changed_y[0]=1-changed_y[0]
    c.candidate_data=lambda *a:(x.copy(),changed_y.copy(),['synthetic']*len(y),[{'id':'synthetic','positive':int(changed_y.sum()),'candidates':len(y)}])
    try:
        c.verifier_fit(*args,out/'mismatch_input',cfg,deadline,resume_from=out/'interrupted/step0200.pt')
        raise AssertionError('Changed targets were accepted')
    except AssertionError as e:
        checks['changed_target_rejected']='Resume guard mismatch' in str(e)
    finally:c.candidate_data=original_data
    try:
        c.verifier_fit(*args,out/'mismatch_config',dict(cfg,verifier_steps=401),deadline,resume_from=out/'interrupted/step0200.pt')
        raise AssertionError('Changed config was accepted')
    except AssertionError as e:
        checks['changed_config_rejected']='Resume guard mismatch' in str(e)
    result={'at':c.now(),'checks':checks,'pass':all(checks.values()),
            'scope':'actual verifier_fit function, synthetic128 candidates, 400steps, controlled Python interruption after200; not OS crash/full data-loader/whole-round resume',
            'source_sha256':c.sha(__file__),'fitter_source_sha256':c.sha(H/'run.py'),
            'input_sha256':c.sha(out/'synthetic_inputs.npz'),'gpu':torch.cuda.get_device_name(0),'torch':torch.__version__}
    c.dump(out/'result.json',result)
    print(result,flush=True)
    assert result['pass']


if __name__=='__main__':main()
