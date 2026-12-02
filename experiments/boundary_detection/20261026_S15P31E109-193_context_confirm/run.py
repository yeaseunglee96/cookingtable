"""OOF proposal -> compact temporal-contrast verifier, user-stopped research.

One invocation completes one immutable research round. Round completion never
sets the overarching research state complete. Old test4/final sets stay sealed.
"""
import argparse
import ctypes
from datetime import datetime
import hashlib
import inspect
import importlib.util
import json
import os
from pathlib import Path
import random
import shutil
import subprocess
import sys
import time
import traceback

import numpy as np
import torch
from torch import nn
from torch.nn import functional as F

H=Path(__file__).resolve().parent;R=H.parents[2]
PREV=H.with_name('20261026_S15P31E109-193_local_research')
sys.path.insert(0,str(PREV));import run as previous
# Avoid resolving ourselves as the imported run when executed/imported by tests.
if Path(previous.__file__).resolve()==Path(__file__).resolve():
    spec=importlib.util.spec_from_file_location('r193_previous',PREV/'run.py')
    previous=importlib.util.module_from_spec(spec);spec.loader.exec_module(previous)
p=previous
read=p.read;dump=p.dump;sha=p.sha;now=p.now

def descriptors(item,scores,family):
    """O(N*d) prefix means, actual timestamp windows; noncausal explicitly."""
    t=item['times'];n=len(t);s=np.asarray(scores,np.float32)
    d=item['features']['difference'];d=d[:,:d.shape[1]//2-1] # 45 actual difference channels, exclude validity.
    mag=np.linalg.norm(d,axis=1)
    parts=[s[:,None],np.r_[0,np.diff(s)][:,None],mag[:,None],np.r_[0,np.diff(mag)][:,None]]
    arrays=[('difference',d)]
    if family in ('embedding','combined'):
        e=item['features']['embedding'];arrays.append(('embedding',e[:,:e.shape[1]//2]))
    if family in ('structure','combined'):
        e=item['features']['structure'];arrays.append(('structure',e[:,:e.shape[1]//2]))
    for name,x in arrays:
        x=np.asarray(x,np.float64);prefix=np.vstack([np.zeros((1,x.shape[1])),np.cumsum(x,axis=0)])
        square=np.r_[0,np.cumsum(np.sum(x*x,axis=1))]
        for w in [2.,4.,8.]:
            # before excludes current; after includes current. Invalid sides have a flag.
            a=np.searchsorted(t,t-w,'left');b=np.arange(n);c=np.searchsorted(t,t+w,'left')
            nl=b-a;nr=c-b
            left=(prefix[b]-prefix[a])/np.maximum(nl,1)[:,None]
            right=(prefix[c]-prefix[b])/np.maximum(nr,1)[:,None]
            dot=np.sum(left*right,axis=1);l2=np.sum(left*left,axis=1);r2=np.sum(right*right,axis=1)
            distance=1-dot/np.maximum(np.sqrt(l2*r2),1e-8)
            contrast=np.maximum(0,.5*(l2+r2)-dot)
            lv=np.maximum(0,(square[b]-square[a])/np.maximum(nl,1)-l2)
            rv=np.maximum(0,(square[c]-square[b])/np.maximum(nr,1)-r2)
            parts.append(np.column_stack([distance,contrast,lv,rv,l2,r2,nl>0,nr>0]))
    out=np.column_stack(parts).astype(np.float32)
    assert len(out)==n and np.isfinite(out).all()
    return out

def proposal_indices(item,scores,cfg):
    times=p.ev.peaks(item['times'],scores,item['mask'],cfg['proposal_threshold'],cfg['proposal_nms_s'])
    return np.searchsorted(item['times'],times)

def proposal_scores(items,scores,cfg):
    output={};counts={}
    for i in items:
        idx=proposal_indices(i,scores[i['id']],cfg);x=np.full(len(i['times']),-1.,np.float32);x[idx]=1.
        output[i['id']]=x;counts[i['id']]=len(idx)
    return output,counts

def candidate_data(items,scores,family,cfg):
    xs=[];ys=[];groups=[];records=[]
    for i in items:
        idx=proposal_indices(i,scores[i['id']],cfg);features=descriptors(i,scores[i['id']],family)
        refs=np.asarray(i['bounds']);candidate_t=i['times'][idx]
        distance=np.abs(candidate_t[:,None]-refs[None,:]).min(1) if len(refs) else np.full(len(idx),np.inf)
        target=(distance<=cfg['positive_tolerance_s']).astype(np.float32)
        xs.append(features[idx]);ys.append(target);groups.extend([i['original']]*len(idx))
        records.append({'id':i['id'],'indices':idx.tolist(),'positive':int(target.sum()),'candidates':len(idx)})
    return np.concatenate(xs),np.concatenate(ys),groups,records

class Verifier(nn.Module):
    def __init__(self,dim,width):
        super().__init__();self.net=nn.Sequential(nn.Linear(dim,width),nn.GELU(),nn.Linear(width,width),nn.GELU(),nn.Linear(width,1))
    def forward(self,x):return self.net(x).squeeze(-1)

def sample_candidates(rng,groups,size,policy):
    if policy=='candidate_uniform':return rng.integers(0,len(groups),size=size)
    assert policy=='original_uniform'
    names=sorted(set(groups));members=[np.flatnonzero(np.asarray(groups)==name) for name in names]
    chosen=rng.integers(0,len(names),size=size)
    within=rng.random(size)
    return np.asarray([members[g][min(int(u*len(members[g])),len(members[g])-1)] for g,u in zip(chosen,within)],dtype=np.int64)


def verifier_fit(items,oof,family,cap,seed,out,cfg,deadline,resume_from=None,sampling='candidate_uniform'):
    out.mkdir(parents=True,exist_ok=False)
    x,y,groups,records=candidate_data(items,oof,family,cfg)
    assert len(x)>0 and y.sum()>0
    mean=x.mean(0);std=np.maximum(x.std(0),1e-5);norm=np.clip((x-mean)/std,-10,10)
    random.seed(seed);np.random.seed(seed);torch.manual_seed(seed);torch.cuda.manual_seed_all(seed)
    model=Verifier(x.shape[1],32).cuda();opt=torch.optim.AdamW(model.parameters(),lr=.001,weight_decay=.005)
    def array_sha(value):
        value=np.ascontiguousarray(value)
        return hashlib.sha256(str((value.dtype.str,value.shape)).encode()+value.tobytes()).hexdigest()
    source_files={str(Path(__file__).resolve())}
    for function in [Verifier.forward,candidate_data,descriptors]:
        filename=inspect.getsourcefile(function)
        if filename:source_files.add(str(Path(filename).resolve()))
    guard={'x_sha256':array_sha(x),'y_sha256':array_sha(y),
           'groups_sha256':hashlib.sha256(json.dumps(groups).encode()).hexdigest(),
           'config_sha256':hashlib.sha256(json.dumps(cfg,sort_keys=True).encode()).hexdigest(),
           'source_sha256':{f:sha(f) for f in sorted(source_files)},'architecture':repr(model),
           'torch':torch.__version__,'cuda':torch.version.cuda,'python':sys.version,
           'gpu':torch.cuda.get_device_name(0),'cpu_threads':torch.get_num_threads(),
           'deterministic_algorithms':torch.are_deterministic_algorithms_enabled(),
           'cudnn_deterministic':torch.backends.cudnn.deterministic,'cudnn_benchmark':torch.backends.cudnn.benchmark,
           'matmul_tf32':torch.backends.cuda.matmul.allow_tf32,'cudnn_tf32':torch.backends.cudnn.allow_tf32,
           'cublas_workspace_config':os.environ.get('CUBLAS_WORKSPACE_CONFIG'),'sampling':sampling}
    xx=torch.from_numpy(norm).cuda();yy=torch.from_numpy(y).cuda()
    weight=min(cap,float((len(y)-y.sum())/max(y.sum(),1.)))
    rng=np.random.default_rng(seed);start_step=0
    if resume_from:
        ck=torch.load(resume_from,map_location='cpu',weights_only=False)
        assert ck.get('resume_guard')==guard,'Resume guard mismatch: input/config/source/environment must match; historical unguarded checkpoints require their frozen driver'
        assert ck['family']==family and ck['cap']==cap and ck['seed']==seed
        assert ck.get('sampling','candidate_uniform')==sampling,'Resume sampling policy changed'
        np.testing.assert_array_equal(mean,ck['mean']);np.testing.assert_array_equal(std,ck['std'])
        model.load_state_dict(ck['state_dict']);opt.load_state_dict(ck['optimizer'])
        rng.bit_generator.state=ck['numpy_rng'];torch.set_rng_state(ck['torch_rng']);torch.cuda.set_rng_state_all(ck['cuda_rng'])
        start_step=ck['step']
        torch.save(ck,out/f'step{start_step:04d}.pt')
    start=time.perf_counter();torch.cuda.reset_peak_memory_stats();history=[]
    for step in range(start_step+1,cfg['verifier_steps']+1):
        if (H/'STOP').exists() or time.time()>deadline:raise InterruptedError('User stop/deadline safety boundary; checkpoint retained')
        idx=torch.from_numpy(sample_candidates(rng,groups,min(512,len(y)),sampling)).cuda()
        logits=model(xx[idx]);loss=F.binary_cross_entropy_with_logits(logits,yy[idx],pos_weight=torch.tensor(weight,device='cuda'))
        assert torch.isfinite(loss);opt.zero_grad(set_to_none=True);loss.backward();torch.nn.utils.clip_grad_norm_(model.parameters(),5);opt.step()
        if step%200==0 or step==cfg['verifier_steps']:
            ck={'state_dict':{k:v.detach().cpu().clone() for k,v in model.state_dict().items()},'optimizer':opt.state_dict(),
                'mean':mean,'std':std,'family':family,'cap':cap,'seed':seed,'step':step,
                'numpy_rng':rng.bit_generator.state,'torch_rng':torch.get_rng_state(),'cuda_rng':torch.cuda.get_rng_state_all(),'sampling':sampling,'resume_guard':guard}
            torch.save(ck,out/f'step{step:04d}.pt');history.append({'step':step,'loss':float(loss.detach().cpu())})
    ckpath=out/f"step{cfg['verifier_steps']:04d}.pt"
    receipt={'family':family,'cap':cap,'seed':seed,'candidate_count':len(y),'positive_count':int(y.sum()),
             'sampling':sampling,
             'resume_guard':guard,
             'dimension':x.shape[1],'parameters':sum(z.numel() for z in model.parameters()),'wall_s':time.perf_counter()-start,
             'peak_allocated_bytes':torch.cuda.max_memory_allocated(),'normalization_train_only':True,
             'training_originals':sorted(set(groups)),'training_candidates':records,'history':history,
             'checkpoint_sha256':sha(ckpath),'resume_from':str(resume_from) if resume_from else None}
    dump(out/'receipt.json',receipt);del opt,xx,yy;torch.cuda.empty_cache()
    return model,mean,std,receipt

def verifier_predict(model,items,stage1,family,mean,std,cfg,combine='verifier'):
    scores={};durations=[];model.eval()
    with torch.inference_mode():
        for i in items:
            torch.cuda.synchronize();start=time.perf_counter()
            idx=proposal_indices(i,stage1[i['id']],cfg);x=descriptors(i,stage1[i['id']],family)[idx]
            out=np.full(len(i['times']),-1.,np.float32)
            if len(idx):
                pred=torch.sigmoid(model(torch.from_numpy(np.clip((x-mean)/std,-10,10)).cuda())).cpu().numpy()
                if combine=='product':pred=pred*stage1[i['id']][idx]
                out[idx]=pred
            torch.cuda.synchronize();wall=time.perf_counter()-start;durations.append((i['duration'],wall))
            scores[i['id']]=out
    return scores,{'verifier_with_descriptor_rtf':sum(s for d,s in durations)/sum(d for d,s in durations),
                   'clip_latency_p95_s':float(np.percentile([s for d,s in durations],95)),
                   'scope':'warm cache; includes descriptor CPU+proposal+transfer+MLP+return, excludes stage1/decode/encoder/IO'}

def save_report(out,rows,cfg,state,extra=None):
    header=f'''# 전후 문맥 확인으로 경계 후보의 오탐을 줄일 수 있는가

| 항목 | 내용 |
|---|---|
| 작성 · 상태 | 장효준 요청 · 2026-10-26 · {state}, 팀 결정 전 |
| Jira | S15P31E109-193 · 대표 Story S15P31E109-31 · Epic S1 |
| 질문 | 저비용 후보 생성 후 시간대조 확인이 정밀도와 속도를 함께 개선하는가 |
| 대상 | 기존 AI50 TRAIN22원본 학습·8원본 탐색, validation16은 기노출 개발 자료 |
| 정답 성격 | D 미검수 AI 참조 · index.csv 값 unreviewed_ai_only |
| 평가 층 | 후보 위치, 조리 의미 판독 정확도 아님 |
| 판독 주체 | 기존 차분TCN+새 후보확인MLP, 고정 인코더 캐시 재사용 |
| 매칭 · 허용 오차 | 일대일 매칭 · ±1·3·5초, 주 조건 ±3초 |
| 예산 | 사용자 중단까지 지속 연구, 각 attempt 최대1800초 안전경계, API직접호출0·RunPod0 |
| 기준선 · 상한 | 차분TCN 기준선과 proposal recall 상한 |
| 개발 · 평가 분할 | TRAIN 내부 원본단위4fold OOF로확인기학습, 탐색8원본 분리, test4·최종평가sealed |
| 코드 · 자료 | protocol.json source hash·의존snapshot·dirty-dependencies.patch·입력SHA, attempt별영수증 |
| 모델 · 비용 | 기존 embeddinggemma 캐시, 새 로컬 확인기. agy연구대화의요청/실제/사용량 별도영수증 |

![지속 연구와 후보 확인](figures/flow.svg)

**그림 1.** 후보를놓친FN·확인기거절을모두최종평가에포함한다. 회차완료는연구종료나운영채택이아니다.

## 요약

쉽게 말하면: 움직임이 큰 지점을 곧바로 경계로 인정하지 않고, 앞뒤 조리 상태가 실제로 달라졌는지 작은 모델로 다시 확인한다. 다른 세션의 비판을 반영하여 후보생성에서 놓친 경계도 실패로 계산한다.

현재 {len(rows)}조건, 상태 {state}. 다음 연구 방향은 결과를보고전환하며 연구전체를자동종료하지않는다.

## 1. 질문과 범위

1차 단순TCN/특징추가에서개선없음. 새로운질문은낮은문턱후보→시간대조확인으로오탐을줄일수있는가이다. 운영변경·DB/서버변경·원본삭제없음.

## 2. 정답 자료

과거와같은미검수AI참조. 원본해시로학습22/탐색8을분리하고, 학습22의stage1점수는원본4fold OOF로생성한다. validation16은과거에노출되었으므로독립검증이라부르지않는다. test4와최종평가미사용.

## 3. 방법과 비교 대상

Stage1은45지역차분과validity/시간차이의TCN. proposal threshold0.10/NMS1초는실행전에고정한다. Stage2는1초이내정답근접성을분류하는MLP이며score·차분크기·2/4/8초전후평균간거리/분산/대조량을입력한다. cheap/embedding/structure/combined를비교한다. prefix합으로전체N×N유사도행렬을만들지않는다. 미래관측을사용하는오프라인방식이다.

UBoCo의TSM지역대조, EfficientGEBD의복잡도대비효율, compressed-video GEBD의temporal contrastive 아이디어를참고한자체응용이다. 초록만확인했으며 BoCo/RTP·압축비디오모델·논문수치재현이아니다. config.yaml에원문URL과읽은범위를기록했다.

## 4. 측정 방법

전체참조를분모로한P/R/F1과FP/유효분·짧은구간경계누락. proposal oracle recall상한을별도로기록한다. 확인기통과후표본만평가하는선택편향을금지한다. descriptor+확인기속도와stage1·파일decode·인코더비용을분리한다. 기존마스크/일대일매칭을유지한다. 제안탐색조건 P0.60/R0.40은운영채택확정기준이아니다.

## 5. 결과

| ID | P (%) | R (%) | F1 (%) | 반복 수 · 범위 |
|---|---:|---:|---:|---|
'''
    for row in rows:
        m=row['selection']['micro']['3'];header+=f"| {row['id']} | {100*m['precision']:.2f} | {100*m['recall']:.2f} | {100*m['f1']:.2f} | seed104 1회 |\n"
    if not rows:header+='| 미실행 | 미측정 | 미측정 | 미측정 | 0회 |\n'
    header+='''
기존baseline보다좋아졌는지동일분할·동일매칭에서판단한다. 연구결과가나빠도원자료·체크포인트를보존한다.

## 6. 무엇을 놓쳤나 (사례)

| 영상 | 시각 | 사건 | 결과 | 원인 분류 | 설명 |
|---|---|---|---|---|---|
| 미분석 | 해당 없음 | 해당 없음 | 미판정 | 기타 | FP/FN원인분류는추가관찰전확정하지않음 |

## 7. 다음 단계에 주는 것 (제안)

개선없으면proposal누락·표현의문맥한계·라벨모호성을구분하고다른방법으로전환한다. 같은탐색을무의미하게반복하지않는다. 세션협의는coordination.md에누적하고Jira193에요약한다.

## 8. 한계

미검수AI참조·기노출개발자료·조건선택편향. Stage1 OOF모델학습원본수와전체학습모델간점수분포차이가있다. 기존인코더특징의시간시야와2/4/8초문맥이합쳐져짧은투입을지울수있으므로누락률도확인한다. 실제모델미보고는unknown, 사용량null을0으로꾸미지않는다.

## 9. 재현

기존 attention runtime python으로 이폴더 run.py --run 새ID. --resume은동일입력/코드해시일때새attempt에이어가고성공trial은재사용한다. 코드/설정변경은새run. STOP시체크포인트/영수증보존. protocol.json·attempts/attemptNNN/·state.json참조.

## 10. 정정 이력

| 날짜 | 바꾼 곳 | 이유 | 수치·판단 영향 |
|---|---|---|---|
| 2026-10-26 | 신규 회차 | 사용자 지속지시·다른세션검토 | 1차기록불변 |
'''
    if extra:header+='\n현재 상태: '+json.dumps(extra,ensure_ascii=False)+'\n'
    (out/'report.md').write_text(header,encoding='utf-8');(out/'figures').mkdir(exist_ok=True)
    labels=['OOF 후보 학습','낮은 문턱 제안','전후 문맥 확인','전체 P/R·속도','실패분석→다음회차'];nodes=[]
    for j,label in enumerate(labels):
        x=20+220*j;nodes.append(f'<g data-step="{j+1}" data-label="{label}"><rect x="{x}" y="25" width="195" height="75" rx="8" fill="white" stroke="#8050b9"/><text x="{x+97}" y="68" text-anchor="middle" font-size="16">{label}</text>'+ (f'<path class="flow-line" d="M{x+195} 62H{x+220}" stroke="#8050b9" marker-end="url(#c193-arrow)"/>' if j<4 else '')+'</g>')
    (out/'figures/flow.svg').write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1120 125" font-family="Pretendard,sans-serif"><title>지속 연구와후보확인</title><desc>OOF학습과후보확인후전체성능으로판단하고연구를계속한다</desc><defs><marker id="c193-arrow" markerWidth="8" markerHeight="8" refX="7" refY="3" orient="auto"><path d="M0 0L7 3L0 6" fill="#8050b9"/></marker></defs>'+''.join(nodes)+'</svg>',encoding='utf-8')
    for script,options in [('check.js',['--strict']),('build.js',['--html'])]:
        result=subprocess.run(['node','tools/reports/md_report/'+script,str(out/'report.md'),*options],cwd=R,capture_output=True,text=True,encoding='utf-8',errors='replace')
        (out/(script+'.log')).write_text(result.stdout+result.stderr,encoding='utf-8');assert result.returncode==0

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--run',required=True);parser.add_argument('--resume',action='store_true');args=parser.parse_args()
    cfg=read(H/'config.yaml');out=H/'runs'/args.run
    if not args.resume:out.mkdir(parents=True,exist_ok=False)
    else:assert out.exists() and not (out/'round_completion.json').exists()
    attempt_no=len(list((out/'attempts').glob('attempt*')))+1 if (out/'attempts').exists() else 1
    attempt=out/'attempts'/f'attempt{attempt_no:03d}';attempt.mkdir(parents=True)
    state=read(out/'state.json') if (out/'state.json').exists() else {'research_state':'active','completed_trials':[],'stage1_folds':{}}
    deadline=time.time()+cfg['per_attempt_max_seconds'];rows=read(out/'results.json')['rows'] if (out/'results.json').exists() else []
    lock=H/'active.lock';fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY);os.write(fd,str(os.getpid()).encode());os.close(fd)
    sources=[H/'run.py',H/'config.yaml',PREV/'run.py',PREV/'agy_context.py',p.OLD/'ai50_model.py',p.OLD/'ai50_evaluate.py']
    source_hashes={str(x.relative_to(R)):sha(x) for x in sources}
    try:
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000001)
        torch.set_num_threads(4);torch.cuda.set_per_process_memory_fraction(.7)
        torch.backends.cudnn.benchmark=False;torch.backends.cudnn.deterministic=True
        env_values={}
        for line in (R.parent/'.env').read_text('utf-8-sig').splitlines():
            key,sep,value=line.partition('=')
            if sep and key.strip() in ('GEMINI_API_KEY','GEMINI_MODEL','GEMINI_THINKING_LEVEL'):
                env_values[key.strip()]=value.strip().strip('\"').strip("'")
        assert env_values.get('GEMINI_API_KEY') and env_values.get('GEMINI_MODEL')=='gemini-3.8-flash' and env_values.get('GEMINI_THINKING_LEVEL')=='medium'
        del env_values
        train,tune,exposed,inputs,groups=p.load_data()
        if args.resume:
            protocol=read(out/'protocol.json');assert protocol['source_sha256']==source_hashes;assert protocol['inputs']==inputs
        else:
            snap=out/'source';snap.mkdir()
            for x in sources:
                target=snap/x.relative_to(R);target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(x,target)
            patch=subprocess.check_output(['git','diff','--binary','HEAD','--',*[str(x.relative_to(R)) for x in sources]],cwd=R)
            (out/'dirty-dependencies.patch').write_bytes(patch)
            dump(out/'protocol.json',{'started_at':now(),'jira':cfg['jira'],'source_sha256':source_hashes,'inputs':inputs,
                 'git_head':subprocess.check_output(['git','rev-parse','HEAD'],cwd=R,text=True).strip(),
                 'dirty_patch_sha256':sha(out/'dirty-dependencies.patch'),'source_snapshot':'source/ with original relative paths',
                 'evaluation_exposure':{'train_search8':'exposed search','validation16':'previously_exposed_development','test4':'sealed','official_final':'sealed'},
                 'config':cfg,'gpu':torch.cuda.get_device_name(0),'torch':torch.__version__,
                 'parent_round':str(PREV/'runs/night_v1'),'direct_api_calls':0,'runpod_calls':0,
                 'train_originals':sorted({i['original'] for i in train}),'search_originals':sorted({i['original'] for i in tune})})
        dump(attempt/'start.json',{'at':now(),'research_state':'active','resume':args.resume,'source_sha256':source_hashes})
        save_report(out,rows,cfg,'OOF 준비 중')
        # Stage1 full model uses the previous fixed baseline specification.
        oldrows=read(PREV/'runs/night_v1/results.json')['rows'];base=oldrows[0];bcfg=read(PREV/'config.yaml')
        fullck=PREV/'runs/night_v1/trials'/base['id']/'checkpoint.pt'
        ck=torch.load(fullck,map_location='cpu',weights_only=False);stage1=p.Head(len(ck['mean']),base['spec']).cuda();stage1.load_state_dict(ck['state_dict'])
        stage1_tune,stage1_speed=p.predict(stage1,tune,p.matrices(tune,'difference'),ck['mean'],ck['std'],repeats=3)
        old_baseline=p.metric(tune,stage1_tune,base['selection']['threshold'],base['selection']['nms_s'])
        dump(out/'baseline.json',{'metrics':old_baseline,'speed':stage1_speed,'checkpoint_sha256':sha(fullck)})
        oof={};originals=sorted({i['original'] for i in train});rng=np.random.default_rng(193);order=rng.permutation(originals).tolist();foldmap={g:j%4 for j,g in enumerate(order)}
        for fold in range(4):
            if (H/'STOP').exists():raise InterruptedError('User stop requested')
            held=[i for i in train if foldmap[i['original']]==fold];fit=[i for i in train if foldmap[i['original']]!=fold]
            assert not {i['original'] for i in held}&{i['original'] for i in fit}
            if str(fold) in state['stage1_folds']:
                path=out/state['stage1_folds'][str(fold)]
                with np.load(path/'scores.npz') as z:scores={i['id']:z[i['id']].copy() for i in held}
            else:
                path=attempt/'stage1'/f'fold{fold}'
                dump(out/'progress.json',{'research_state':'active','stage':'stage1_oof','fold':fold,'at':now(),'attempt':attempt.name})
                scores,receipt=p.fit(fit,held,base['spec'],cfg['baseline_seed'],path,bcfg,deadline)
                state['stage1_folds'][str(fold)]=str(path.relative_to(out));dump(out/'state.json',state)
            oof.update(scores)
        assert set(oof)=={i['id'] for i in train};np.savez_compressed(out/'oof_proposal_scores.npz',**oof)
        dump(out/'oof_audit.json',{'foldmap':foldmap,'train_originals':originals,'excluded_same_original':True})
        _,counts=proposal_scores(tune,stage1_tune,cfg)
        proposal_report=p.metric(tune,stage1_tune,cfg['proposal_threshold'],cfg['proposal_nms_s'])
        dump(out/'proposal_oracle.json',{'metrics':proposal_report,'counts':counts,'scope':'all references including proposal misses; exact original stage1 peaks'})
        families=['cheap','embedding','structure','combined'];trialno=0
        for family in families:
            for cap in [1,4]:
                for combine in ['verifier','product']:
                    trialno+=1;trialid=f'c{trialno:03d}'
                    if trialid in state['completed_trials']:continue
                    if (H/'STOP').exists() or time.time()>deadline-30:raise InterruptedError('User stop/attempt time boundary')
                    modeldir=attempt/'models'/f'{family}_cap{cap}'
                    receiptpath=modeldir/'receipt.json'
                    if receiptpath.exists():
                        rec=read(receiptpath);vck=torch.load(modeldir/f"step{cfg['verifier_steps']:04d}.pt",map_location='cpu',weights_only=False)
                        model=Verifier(len(vck['mean']),32).cuda();model.load_state_dict(vck['state_dict']);mean,std=vck['mean'],vck['std']
                    else:
                        older=sorted((out/'attempts').glob(f'attempt*/models/{family}_cap{cap}/step*.pt'))
                        resume_checkpoint=older[-1] if older else None
                        model,mean,std,rec=verifier_fit(train,oof,family,cap,cfg['baseline_seed'],modeldir,cfg,deadline,resume_checkpoint)
                    scores,speed=verifier_predict(model,tune,stage1_tune,family,mean,std,cfg,combine)
                    selection=p.choose(tune,scores,bcfg)
                    row={'id':trialid,'family':family,'cap':cap,'combine':combine,'selection':selection,'speed':speed,
                         'model_dir':str(modeldir.relative_to(out)),'receipt':rec,
                         'parent_trial':'night_v1/trial001','hypothesis':'before-after contrast confirmation reduces false positives',
                         'falsification':'no P/R gain at fixed split or excessive lost short boundaries/latency'}
                    rows.append(row);state['completed_trials'].append(trialid)
                    trialdir=attempt/'trials'/trialid;trialdir.mkdir(parents=True);dump(trialdir/'result.json',row);np.savez_compressed(trialdir/'scores.npz',**scores)
                    dump(out/'results.json',{'rows':rows});dump(out/'state.json',state)
                    dump(out/'progress.json',{'research_state':'active','stage':'verifier_search','trial':trialid,'completed':len(rows),'at':now(),'attempt':attempt.name})
                    save_report(out,rows,cfg,'후보 확인 탐색 중')
                    print(trialid,family,cap,combine,selection['micro']['3'],speed,flush=True)
                    del model;torch.cuda.empty_cache()
        def rank(row):
            m=row['selection']['micro']['3'];return (m['precision']>=.6 and m['recall']>=.4,m['f1'],m['precision'])
        best=max(rows,key=rank);dump(out/'selection_freeze.json',{'at':now(),'best':best['id'],'all_trials':state['completed_trials'],
             'scope':'TRAIN internal search, no audit-driven tuning','baseline':old_baseline['micro'],'promotion_allowed':False})
        # Previously exposed validation diagnostics after selection freeze, no test4 forwards.
        stage1_exp,_=p.predict(stage1,exposed,p.matrices(exposed,'difference'),ck['mean'],ck['std'],repeats=1)
        vck=torch.load(out/best['model_dir']/f"step{cfg['verifier_steps']:04d}.pt",map_location='cpu',weights_only=False)
        model=Verifier(len(vck['mean']),32).cuda();model.load_state_dict(vck['state_dict'])
        scores,vspeed=verifier_predict(model,exposed,stage1_exp,best['family'],vck['mean'],vck['std'],cfg,best['combine'])
        exp=p.metric(exposed,scores,best['selection']['threshold'],best['selection']['nms_s'])
        checks=p.verify(exposed,scores,best['selection'])
        dump(out/'exposed_development.json',{'exposure':'previously_exposed_development_not_independent_test',
             'baseline':p.metric(exposed,stage1_exp,base['selection']['threshold'],base['selection']['nms_s']),
             'candidate':exp,'speed':vspeed,'verification':checks})
        assert all(sha(R/k)==v for k,v in source_hashes.items())
        result={'at':now(),'round_status':'COMPLETE','research_state':'active','end_reason':'finite_hypothesis_round_complete_next_method_required',
                'trials':len(rows),'best':best['id'],'promotion_allowed':False,'test4_evaluated':False,'direct_api_calls':0,'runpod_calls':0}
        save_report(out,rows,cfg,'회차 완료·연구 지속',result)
        dump(out/'round_completion.json',result);dump(attempt/'end.json',result)
        dump(out/'progress.json',result)
    except Exception as e:
        reason='user_or_attempt_boundary' if isinstance(e,InterruptedError) else 'execution_failure'
        failure={'at':now(),'research_state':'active','attempt_status':'INTERRUPTED' if isinstance(e,InterruptedError) else 'FAILED',
                 'end_reason':reason,'traceback':traceback.format_exc(),'resume_from':state}
        dump(attempt/'failure.json',failure);dump(out/'progress.json',failure);raise
    finally:
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000000);lock.unlink(missing_ok=True)

if __name__=='__main__':main()
