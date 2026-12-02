"""Matched Gemma multibranch temporal-shape experiment. No model API calls."""
import argparse, copy, ctypes, hashlib, json, os, pathlib, platform, random, shutil, subprocess, sys, time, traceback
import numpy as np
import torch
from torch import nn
from torch.nn import functional as F

H=pathlib.Path(__file__).resolve().parent
R=H.parents[2]
A=H.with_name('20261023_attention_transition')
OLD=H.with_name('20261022_S15P31E109-134_ai50_best_embedding_signals')
sys.path.insert(0,str(A))
import benchmark as b
c=b.c
SESSION='codex-shape-20261023'
DIMS=[1536,1632,46,5]

class Branch(nn.Module):
    def __init__(self, dim, width):
        super().__init__()
        self.proj=nn.Conv1d(dim,width,1)
        self.layers=nn.ModuleList([nn.Conv1d(width,width,3,padding=d,dilation=d) for d in [1,2,4]])
    def forward(self,x):
        h=F.gelu(self.proj(x))
        for layer in self.layers:h=h+F.gelu(layer(h))
        return h

class ShapeModel(nn.Module):
    def __init__(self,cfg,arm):
        super().__init__()
        self.attention=arm.startswith('attention_')
        self.branches=nn.ModuleList([Branch(d,cfg['branch_width']) for d in DIMS])
        self.input=nn.Conv1d(4*cfg['branch_width'],cfg['width'],1)
        self.layers=nn.ModuleList([nn.Conv1d(cfg['width'],cfg['width'],3,padding=d,dilation=d) for d in ([] if arm.endswith('_point') else cfg['dilations'])])
        self.output=nn.Conv1d(cfg['width'],1,1)
    def forward(self,x):
        xs=x.split(DIMS,dim=1)
        hs=[branch(z) for branch,z in zip(self.branches,xs)]
        hs[1]=hs[1]*(1. if self.attention else 0.)
        h=F.gelu(self.input(torch.cat(hs,dim=1)))
        for layer in self.layers:h=h+F.gelu(layer(h))
        return self.output(h).squeeze(1)

def load(cfg):
    splits,receipts=b.load_items('gemma','embedding')
    kc=c.read(A/'config.yaml')
    for items in splits.values():
        for i in items:
            with np.load(A/'features/gemma'/(i['id']+'.npz')) as z:
                e=b.unit(z['embedding'].copy())
                g=z['attention_graph'].copy()
            ed=np.r_[np.zeros_like(e[:1]),np.abs(e[1:]-e[:-1])]
            gd=np.r_[np.zeros_like(g[:1]),np.abs(g[1:]-g[:-1])]
            k,_,_=b.kts_signals(e,i['times'],i['duration_s'],kc)
            sig=np.column_stack([i['arrays']['difference'],i['arrays']['difference_valid'].astype(np.float32)])
            i['features']=np.column_stack([e,ed,g,gd,sig,k]).astype(np.float32)
            assert i['features'].shape==(len(i['times']),sum(DIMS)) and np.isfinite(i['features']).all()
            i['x']={}
    return splits,receipts

def seed_all(seed):
    random.seed(seed);np.random.seed(seed);torch.manual_seed(seed);torch.cuda.manual_seed_all(seed)

def normalized(i,mean,std):return np.clip((i['features']-mean)/std,-10,10).astype(np.float32)

def predict(model,items,mean,std,device):
    model.eval()
    with torch.inference_mode():
        return {i['id']:torch.sigmoid(model(torch.from_numpy(normalized(i,mean,std).T.copy())[None].to(device)))[0].cpu().numpy() for i in items}

def state_hash(state):return hashlib.sha256(b''.join(v.detach().cpu().contiguous().numpy().tobytes() for v in state.values())).hexdigest()

def fit(train,val,cfg,arm,seed,out):
    seed_all(seed)
    joined=np.concatenate([i['features'][i['mask']] for i in train])
    mean=joined.mean(0);std=np.maximum(joined.std(0),cfg['std_floor']);del joined
    model=ShapeModel(cfg,arm).cuda();initial=state_hash(model.state_dict())
    params=sum(p.numel() for p in model.parameters())
    opt=torch.optim.AdamW(model.parameters(),lr=cfg['lr'],weight_decay=cfg['weight_decay'])
    positive=sum(float(i['y'][i['mask']].sum()) for i in train)
    count=sum(int(i['mask'].sum()) for i in train)
    w=torch.tensor(min(30.,(count-positive)/max(positive,1)),device='cuda')
    prepared=[(torch.from_numpy(normalized(i,mean,std).T.copy()).cuda(),torch.from_numpy(i['y']).cuda(),torch.from_numpy(i['mask']).cuda()) for i in train]
    valid=[(torch.from_numpy(normalized(i,mean,std).T.copy())[None].cuda(),torch.from_numpy(i['y']).cuda(),torch.from_numpy(i['mask']).cuda()) for i in val]
    rng=np.random.default_rng(seed);order=hashlib.sha256();history=[];best=float('inf');best_state=None;start=time.perf_counter()
    for step in range(1,cfg['steps']+1):
        model.train();xs=[];ys=[];ms=[]
        for _ in range(cfg['batch']):
            j=int(rng.integers(len(prepared)));x,y,m=prepared[j]
            first=int(rng.integers(max(1,x.shape[1]-cfg['crop_samples']+1)))
            order.update(f'{j}:{first};'.encode());end=first+cfg['crop_samples'];pad=max(0,end-len(y))
            xs.append(F.pad(x[:,first:end],(0,pad)));ys.append(F.pad(y[first:end],(0,pad)));ms.append(F.pad(m[first:end],(0,pad)))
        mask=torch.stack(ms);target=torch.stack(ys)
        logits=model(torch.stack(xs));loss=(F.binary_cross_entropy_with_logits(logits,target,pos_weight=w,reduction='none')*mask).sum()/mask.sum().clamp_min(1)
        assert torch.isfinite(loss)
        opt.zero_grad();loss.backward();torch.nn.utils.clip_grad_norm_(model.parameters(),cfg['gradient_clip']);opt.step()
        if step%cfg['validation_every']==0:
            model.eval()
            with torch.inference_mode():value=float(np.mean([float(F.binary_cross_entropy_with_logits(model(x)[0][m],y[m],pos_weight=w).cpu()) for x,y,m in valid]))
            history.append(dict(step=step,training_loss=float(loss.detach().cpu()),validation_bce=value))
            if value<best:best=value;best_step=step;best_state={k:v.detach().cpu().clone() for k,v in model.state_dict().items()}
            print(arm,seed,step,'val',round(value,6),flush=True)
    model.load_state_dict(best_state);out.mkdir(parents=True)
    torch.save(dict(state_dict=best_state,mean=mean,std=std,arm=arm),out/'best.pt')
    rec=dict(arm=arm,seed=seed,steps=cfg['steps'],best_step=best_step,validation_bce=best,history=history,parameters=params,initial_state_sha256=initial,sample_order_sha256=order.hexdigest(),checkpoint_sha256=c.sha(out/'best.pt'),normalization_sha256=hashlib.sha256(mean.tobytes()+std.tobytes()).hexdigest(),train_ids=[i['id'] for i in train],validation_ids=[i['id'] for i in val],elapsed_s=time.perf_counter()-start)
    c.dump(out/'receipt.json',rec)
    scores=predict(model,val,mean,std,'cuda')
    del model,prepared,valid;torch.cuda.empty_cache()
    return scores,rec

def restore(directory,items,cfg,arm,device):
    ss=[]
    for seed in cfg['seeds']:
        ck=torch.load(directory/f'seed{seed}'/'best.pt',map_location='cpu',weights_only=False)
        model=ShapeModel(cfg,arm).to(device);model.load_state_dict(ck['state_dict'])
        ss.append(predict(model,items,ck['mean'],ck['std'],device));del model
    return b.mean_scores(ss,items)

def verify_counts(items,scores,report):
    totals={str(t):[0,0,0] for t in [1,3]}
    # Reconstruct exactly the masked peak candidates, then use independent Hungarian counts.
    for i in items:
        pred=np.asarray(b.ev.peaks(i['times'],scores[i['id']],i['mask'],report['threshold'],2.),dtype=np.float64)
        refs=b.am.eligible_boundaries(i['meta'])
        for t in [1,3]:totals[str(t)]=[a+z for a,z in zip(totals[str(t)],c.counts(pred,refs,t))]
    for t,n in totals.items():
        expected=report['micro'][t]
        assert n==[expected[k] for k in ['tp','fp','fn']],(t,n,expected)
    return totals

def make_report(out,results):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    rows=results['rows'];labels=[r['arm'] for r in rows]
    fig,ax=plt.subplots(figsize=(10,5));x=np.arange(len(rows));w=.36
    ax.bar(x-w/2,[100*r['validation']['1']['f1'] for r in rows],w,label='Validation')
    ax.bar(x+w/2,[100*r['development_test']['1']['f1'] for r in rows],w,label='Development test')
    ax.set(xticks=x,xticklabels=labels,ylabel='Boundary F1 +/-1 sec (%)',ylim=(0,100));ax.legend();fig.tight_layout();fig.savefig(out/'comparison.png',dpi=160);plt.close(fig)
    table=''.join(f"<tr><td>{r['arm']}</td><td>{100*r['validation']['1']['f1']:.2f}</td><td>{100*r['development_test']['1']['f1']:.2f}</td></tr>" for r in rows)
    html='''<!doctype html><html lang="ko"><meta charset="utf-8"><style>body{font-family:system-ui;max-width:1000px;margin:40px auto;line-height:1.7;padding:20px}td,th{padding:10px;border-bottom:1px solid #ddd}img{width:100%}</style><h1>AI50: 신호별 시간 패턴 학습 후 결합</h1><p>미검수 AI 참조 일치도. 이전에 노출된 개발 테스트4원본이며 독립 사람 정답 정확도가 아니다.</p><p>공통 임베딩·RGB/밝기45차분·KTS5곡선의 각 시간 패턴을 독립 분기로 학습한 뒤 결합한다. attention arm만 attention 관계 분기 출력을 추가한다. 정규화는 TRAIN 유효 표본에만 맞추며, 강도와 시간 형태를 함께 사용한다. 두 군의 모델 구조·초기화·훈련 표본 순서는 같다. 비활성 attention 분기를 포함한 총 파라미터 수가 같아도 유효 학습 용량은 다르다.</p><p>주 비교: baseline_context 대 attention_context. _point도 각 분기의 시간 학습은 유지하고 최종 결합부만 같은 시점이다. _context는 결합부에도 전후 패턴 학습을 추가한다. 모두 오프라인 방식이다.</p><table><tr><th>조건</th><th>검증 F1 ±1초 %</th><th>개발 F1 ±1초 %</th></tr>'''+table+'''</table><img src="comparison.png"><p>어제 46.64%는 다른 구조의 7채널 곡선 재학습 참고값이다. 신규 두 군의 동등조건 직접 비교와 구분한다. 현재 신호는 RGB/밝기 지역 차분으로 HSV 자체가 아니다. 모든 65클립을 추출했고 점수는 동일 16검증/4개발 원본으로 나눠 산출했다.</p><p><a href="results.json">전체 수치</a> · <a href="verification.json">검증</a> · <a href="protocol.json">설계·입력·소스 기록</a> · <a href="selection_freeze.json">평가 전 선택 고정</a></p></html>'''
    (out/'report.html').write_text(html,encoding='utf-8')

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--run',default='shape_v1');args=parser.parse_args()
    out=H/'runs'/args.run
    assert not out.exists(),'New run name required; never overwrite historical results'
    out.mkdir(parents=True);cfg=c.read(H/'config.yaml');start=time.perf_counter()
    torch.set_num_threads(4);torch.backends.cudnn.benchmark=False;torch.backends.cudnn.deterministic=True
    torch.backends.cuda.matmul.allow_tf32=False;torch.backends.cudnn.allow_tf32=False
    c.dump(out/'progress.json',dict(status='preparing',pid=os.getpid()))
    splits,receipts=load(cfg)
    train=b.eligible(splits['train']);val=b.eligible(splits['validation'])
    source=out/'source';source.mkdir()
    for p in [H/'run.py',H/'config.yaml',H/'README.md',A/'benchmark.py',OLD/'temporal.py',OLD/'signals.py',OLD/'ai50_evaluate.py',OLD/'ai50_model.py',OLD/'pipeline.py']:
        shutil.copyfile(p,source/p.name)
    # Only read the prescribed .env values; never emit a credential or provider call.
    envtext=(R.parent/'.env').read_text(encoding='utf-8-sig')
    envvalues={}
    for line in envtext.splitlines():
        if '=' in line and not line.lstrip().startswith('#'):
            k,v=line.split('=',1)
            if k.strip() in ['GEMINI_API_KEY','GEMINI_MODEL','GEMINI_THINKING_LEVEL']:envvalues[k.strip()]=v.strip().strip('\"').strip("'")
    assert all(envvalues.get(k) for k in ['GEMINI_API_KEY','GEMINI_MODEL','GEMINI_THINKING_LEVEL'])
    protocol=dict(config=cfg,source_hashes={p.name:c.sha(p) for p in source.iterdir()},dataset_sha256=c.sha(b.DATA/'data/dataset.json'),inputs=receipts,
      feature_content_hashes={i['id']:hashlib.sha256(i['features'].tobytes()).hexdigest() for items in splits.values() for i in items},
      split_originals={s:sorted({i['group'] for i in items}) for s,items in splits.items()},split_ids={s:[i['id'] for i in items] for s,items in splits.items()},
      encoder=c.read(A/'gemma-encoder-validation.json'),branch_dims=DIMS,gpu=torch.cuda.get_device_name(0),torch=torch.__version__,python=platform.python_version(),utc=c.now(),
      git_head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=R,text=True).strip(),paid_calls=0,generative_model_invocations=0,
      model_authorization='User explicitly requested Gemma cached embeddings/attention and temporal TCN/KTS benchmark; no new generative labeling or Gemini evaluation',
      configured_generative_model=envvalues['GEMINI_MODEL'],configured_thinking_level=envvalues['GEMINI_THINKING_LEVEL'],
      limitation='Unreviewed AI only; development test previously exposed and informed design; offline KTS; no final-generalization claim; same total architecture with inactive attention branch in baseline')
    del envvalues,envtext
    c.dump(out/'protocol.json',protocol);frozen_source=c.sha(H/'run.py');validations={};fits=[]
    assert np.isfinite(np.concatenate([i['features'] for items in splits.values() for i in items])).all()
    for arm in cfg['arms']:
        ss=[]
        for seed in cfg['seeds']:
            scores,rec=fit(train,val,cfg,arm,seed,out/arm/f'seed{seed}');ss.append(scores);fits.append(rec)
            c.dump(out/'progress.json',dict(status='training_validation',completed_models=len(fits),total_models=len(cfg['arms'])*len(cfg['seeds']),last=f'{arm}/{seed}',elapsed_s=time.perf_counter()-start))
        ensemble=b.mean_scores(ss,splits['validation']);selected,grid=b.select(splits['validation'],ensemble,cfg)
        c.dump(out/arm/'validation_results.json',selected);c.dump(out/arm/'validation_grid.json',grid)
        np.savez_compressed(out/arm/'validation_scores.npz',**ensemble)
        validations[arm]=dict(threshold=selected['threshold'],micro=selected['micro'])
    for suffix in ['point','context']:
        for seed in cfg['seeds']:
            aa=next(r for r in fits if r['arm']=='baseline_'+suffix and r['seed']==seed)
            bb=next(r for r in fits if r['arm']=='attention_'+suffix and r['seed']==seed)
            for key in ['initial_state_sha256','sample_order_sha256','normalization_sha256','parameters']:assert aa[key]==bb[key],key
    assert c.sha(H/'run.py')==frozen_source
    freeze=dict(utc=c.now(),protocol_sha256=c.sha(out/'protocol.json'),validation=validations,primary_pair=cfg['primary_pair'],checkpoint_hashes={p.relative_to(out).as_posix():c.sha(p) for p in out.rglob('best.pt')},new_test_head_forwards_before_freeze=0)
    c.dump(out/'selection_freeze.json',freeze);freeze_sha=c.sha(out/'selection_freeze.json')
    rows=[];checks=[];test=splits['test']
    for arm in cfg['arms']:
        scores=restore(out/arm,test,cfg,arm,'cuda');report=b.score(test,scores,validations[arm]['threshold'])
        c.dump(out/arm/'test_results.json',report);np.savez_compressed(out/arm/'test_scores.npz',**scores)
        cpu=restore(out/arm,test,cfg,arm,'cpu')
        for i in test:
            error=float(np.max(np.abs(scores[i['id']]-cpu[i['id']])));assert error<1e-4
            checks.append(dict(arm=arm,id=i['id'],cpu_gpu_max_abs=error))
        verify_counts(test,scores,report)
        rows.append(dict(arm=arm,validation=validations[arm]['micro'],development_test=report['micro']))
    assert c.sha(out/'selection_freeze.json')==freeze_sha and c.sha(H/'run.py')==frozen_source
    for name,sha in freeze['checkpoint_hashes'].items():assert c.sha(out/name)==sha
    # Explicitly verify that the baseline cannot use attention values after normalization.
    model=ShapeModel(cfg,'baseline_context').eval();x=torch.randn(1,sum(DIMS),35);y=x.clone();y[:,DIMS[0]:sum(DIMS[:2])]=torch.randn_like(y[:,DIMS[0]:sum(DIMS[:2])])*10
    with torch.inference_mode():assert torch.equal(model(x),model(y))
    result=dict(rows=rows,reference_status='unreviewed_ai_only',historical_reference_f1=0.4664,primary_pair=cfg['primary_pair'])
    c.dump(out/'results.json',result);c.dump(out/'fit_receipts.json',fits)
    c.dump(out/'verification.json',dict(status='PASS',cpu_gpu_checks=checks,independent_hungarian_counts=True,matched_initialization_normalization_sample_order=True,baseline_attention_invariance=True,source_and_checkpoint_integrity=True,new_models=len(fits),paid_calls=0))
    make_report(out,result)
    c.dump(out/'completion.json',dict(status='verified_complete',new_models=len(fits),updates=sum(r['steps'] for r in fits),elapsed_s=time.perf_counter()-start,selection_freeze_sha256=freeze_sha))
    c.dump(out/'progress.json',dict(status='verified_complete',elapsed_s=time.perf_counter()-start,report=str(out/'report.html')))
    print(json.dumps(result,ensure_ascii=False),flush=True)

if __name__=='__main__':
    kernel=ctypes.windll.kernel32;kernel.SetThreadExecutionState(0x80000001)
    try:main()
    except Exception as error:
        traceback.print_exc()
        run_name=sys.argv[sys.argv.index('--run')+1] if '--run' in sys.argv else 'shape_v1'
        target=H/'runs'/run_name
        if target.is_dir():c.dump(target/'failure.json',dict(status='failed',error=type(error).__name__,message=str(error),utc=c.now()))
        raise
    finally:kernel.SetThreadExecutionState(0x80000000)
