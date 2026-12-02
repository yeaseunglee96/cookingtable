"""Bounded local research. Search on TRAIN-internal originals, audit once after freeze.

This is an adaptive constrained search over explicit hypotheses, not autonomous
arbitrary code generation. No new labels, paid API calls, RunPod, or test4 forwards.
"""
import argparse
import copy
import ctypes
from datetime import datetime
import hashlib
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
from scipy.optimize import linear_sum_assignment

H = Path(__file__).resolve().parent
R = H.parents[2]
OLD = H.with_name('20261022_S15P31E109-134_ai50_best_embedding_signals')
A = H.with_name('20261023_attention_transition')
DATA = H.with_name('20261022_S15P31E109-128_modular_ai50')
sys.path.insert(0, str(OLD))
import ai50_model as am
import ai50_evaluate as ev
from agy_context import Conversation

def read(p): return json.loads(Path(p).read_text('utf-8-sig'))
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def dump(p, obj):
    p = Path(p); p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix+'.tmp')
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False), encoding='utf-8')
    os.replace(tmp, p)
def now(): return datetime.now().astimezone().isoformat()

def load_data():
    ds = read(DATA/'data/dataset.json')
    manifest = read(A/'features/gemma/manifest.json')
    assert manifest['status'] == 'READY' and manifest['dataset_sha256'] == sha(DATA/'data/dataset.json')
    items = []; inputs = []
    for m in ds['videos']:
        if m['split'] == 'test':
            continue  # Never read held-out feature files or produce held-out predictions.
        assert not m['human_reviewed'] and all(s['reviewed'] is False for s in m['segments'])
        assert sha(DATA/m['feature_path']) == m['feature_sha256']
        raw = am.load_features(DATA, m)
        path = A/'features/gemma'/(m['id']+'.npz')
        receipt = read(path.with_suffix('.json')); assert sha(path) == receipt['sha256']
        with np.load(path, allow_pickle=False) as z:
            np.testing.assert_array_equal(z['timestamps'], raw['timestamps_s'])
            e = z['embedding'].astype(np.float32)
            e /= np.maximum(np.linalg.norm(e, axis=1, keepdims=True), 1e-8)
            g = z['attention_graph'].astype(np.float32)
            s = z['attention_structure'].astype(np.float32)
        d = np.column_stack([raw['difference'], raw['difference_valid']]).astype(np.float32)
        feats = {}
        for name, x in [('difference', d), ('embedding', e), ('attention', g), ('structure', s)]:
            feats[name] = np.column_stack([x, np.r_[np.zeros_like(x[:1]), np.abs(np.diff(x, axis=0))]]).astype(np.float32)
        mask = am.mode_mask(raw, 'fusion')
        items.append(dict(id=m['id'], original=m['original_sha256'], collection=m['source_group'],
                          split=m['split'], meta=m, times=raw['timestamps_s'], duration=m['duration_s'],
                          y=raw['targets'], mask=mask, features=feats,
                          bounds=am.eligible_boundaries(m).tolist(), media=DATA/m['media_path']))
        inputs.append(dict(id=m['id'], original=m['original_sha256'], split=m['split'],
                           feature_sha256=sha(path), source_feature_sha256=m['feature_sha256']))
    groups = {s:sorted({i['original'] for i in items if i['split']==s}) for s in ['train','validation']}
    assert len(groups['train']) == 30 and len(groups['validation']) == 16
    assert not set(groups['train']) & set(groups['validation'])
    assert not {i['collection'] for i in items if i['split']=='train'} & {i['collection'] for i in items if i['split']=='validation'}
    shuffled = np.random.default_rng(193).permutation(groups['train']).tolist()
    search = set(shuffled[:8])
    fit = [i for i in items if i['split']=='train' and i['original'] not in search and i['mask'].any()]
    tune = [i for i in items if i['split']=='train' and i['original'] in search and i['mask'].any()]
    audit = [i for i in items if i['split']=='validation' and i['mask'].any()]
    return fit, tune, audit, inputs, groups

FEATURE_SETS = {
    'difference':['difference'], 'embedding':['embedding'], 'attention':['attention'],
    'structure':['structure'], 'embedding_difference':['embedding','difference'],
    'attention_difference':['attention','difference'], 'structure_difference':['structure','difference'],
    'embedding_attention_difference':['embedding','attention','difference']}

def matrices(items, name):
    return {i['id']:np.column_stack([i['features'][k] for k in FEATURE_SETS[name]]) for i in items}

def metric(items, scores, threshold, nms, prominence=0.):
    totals = {str(t):[0,0,0] for t in [1,3,5]}; rows=[]; minutes=0.; short=[0,0]
    for i in items:
        values = scores[i['id']].copy()
        if prominence:
            from scipy.ndimage import minimum_filter1d
            values = values.copy()
            values[(values-minimum_filter1d(values,size=5,mode='nearest'))<prominence] = -1.
        pred = ev.peaks(i['times'],values,i['mask'],threshold,nms)
        row={'id':i['id'],'predictions_s':pred,'references_s':i['bounds'],'metrics':{}}
        for t in [1,3,5]:
            pairs=ev.match_boundaries(pred,i['bounds'],t)
            nums=[len(pairs),len(pred)-len(pairs),len(i['bounds'])-len(pairs)]
            totals[str(t)]=[a+b for a,b in zip(totals[str(t)],nums)]
            row['metrics'][str(t)]=ev.counts_metric(*nums)
            if t==3:
                mp={a for a,b in pairs}; mr={b for a,b in pairs}
                row['false_positives_s']=[x for x in pred if x not in mp]
                row['missed_s']=[x for x in i['bounds'] if x not in mr]
                short_refs=ev.short_boundaries(i['meta'])
                short[0]+=len(short_refs);short[1]+=sum(x not in mr for x in short_refs)
        rows.append(row)
        minutes+=float(np.sum(i['mask']))/60. # 1fps eligible observation duration; explicitly labelled.
    return {'micro':{t:ev.counts_metric(*n) for t,n in totals.items()},'per_clip':rows,
            'fp_per_eligible_minute':totals['3'][1]/max(minutes,1e-9),
            'short_reference_count':short[0],'short_missed':short[1],
            'short_omission_rate':short[1]/short[0] if short[0] else None,
            'threshold':threshold,'nms_s':nms,'prominence':prominence}

def choose(items, scores, cfg):
    frontier=[]
    for th in np.linspace(.05,.95,19):
        for gap in [1.,2.,3.]:
            # No arbitrary large NMS that silently removes short cooking events.
            m=metric(items,scores,float(th),gap)
            p=m['micro']['3']; feasible=p['precision']>=cfg['precision_floor'] and p['recall']>=cfg['recall_floor']
            key=(feasible, p['f1'] if feasible else p['precision']*min(1.,p['recall']/cfg['recall_floor']), p['recall'])
            frontier.append((key,m))
    return max(frontier,key=lambda z:z[0])[1]

class Head(nn.Module):
    def __init__(self, dim, c):
        super().__init__(); w=c['width']
        self.input=nn.Conv1d(dim,w,1)
        self.layers=nn.ModuleList([nn.Conv1d(w,w,3,padding=d,dilation=d) for d in c['dilations']])
        self.output=nn.Conv1d(w,1,1)
    def forward(self,x):
        h=F.gelu(self.input(x))
        for layer in self.layers:h=h+F.gelu(layer(h))
        return self.output(h).squeeze(1)

def predict(model, items, xs, mean, std, repeats=1):
    model.eval(); result={}; timings=[]
    with torch.inference_mode():
        for i in items:
            # Includes normalization, CPU->GPU, sigmoid and GPU->CPU per clip.
            for rep in range(repeats+1):
                torch.cuda.synchronize(); t=time.perf_counter()
                x=np.clip((xs[i['id']]-mean)/std,-10,10).T.copy()
                y=torch.sigmoid(model(torch.from_numpy(x)[None].cuda()))[0].cpu().numpy()
                torch.cuda.synchronize()
                if rep:timings.append((i['duration'],time.perf_counter()-t))
            result[i['id']]=y
    rtfs=[s/max(d,1e-8) for d,s in timings]
    return result, {'cached_head_rtf':sum(s for d,s in timings)/max(sum(d for d,s in timings),1e-8),
                    'clip_latency_p50_s':float(np.median([s for d,s in timings])),
                    'clip_latency_p95_s':float(np.percentile([s for d,s in timings],95)),
                    'clip_rtf_p95':float(np.percentile(rtfs,95)), 'repeats':repeats,
                    'scope':'warm cached features only; excludes decode/encoder/feature extraction and disk IO'}

def fit(train, tune, spec, seed, folder, cfg, deadline):
    folder.mkdir(parents=True,exist_ok=False)
    random.seed(seed); np.random.seed(seed); torch.manual_seed(seed); torch.cuda.manual_seed_all(seed)
    xs=matrices(train+tune,spec['features'])
    joined=np.concatenate([xs[i['id']][i['mask']] for i in train]); mean=joined.mean(0);std=np.maximum(joined.std(0),1e-5)
    del joined
    model=Head(len(mean),spec).cuda();opt=torch.optim.AdamW(model.parameters(),lr=spec['lr'],weight_decay=.005)
    prepared=[(torch.from_numpy(np.clip((xs[i['id']]-mean)/std,-10,10).T.copy()).cuda(),
               torch.from_numpy(i['y']).float().cuda(),torch.from_numpy(i['mask']).cuda()) for i in train]
    positives=sum(float(i['y'][i['mask']].sum()) for i in train);n=sum(int(i['mask'].sum()) for i in train)
    weight=min(spec['positive_cap'],(n-positives)/max(positives,1.))
    rng=np.random.default_rng(seed);start=time.perf_counter();history=[];torch.cuda.reset_peak_memory_stats()
    for step in range(1,spec['steps']+1):
        if step%20==0 and time.time()>=deadline-30:raise TimeoutError('Training deadline reached')
        model.train();xx=[];yy=[];mm=[]
        for _ in range(cfg['batch']):
            idx=int(rng.integers(len(prepared)));x,y,m=prepared[idx];a=int(rng.integers(max(1,len(y)-cfg['crop_samples']+1)));b=a+cfg['crop_samples'];pad=max(0,b-len(y))
            xx.append(F.pad(x[:,a:b],(0,pad)));yy.append(F.pad(y[a:b],(0,pad)));mm.append(F.pad(m[a:b],(0,pad)))
        target=torch.stack(yy);mask=torch.stack(mm);logits=model(torch.stack(xx))
        loss=F.binary_cross_entropy_with_logits(logits,target,reduction='none',pos_weight=torch.tensor(weight,device='cuda'))
        if spec['loss']=='focal':
            p=torch.sigmoid(logits);pt=p*target+(1-p)*(1-target);loss=loss*(1-pt).pow(2)
        loss=(loss*mask).sum()/mask.sum().clamp_min(1)
        if not torch.isfinite(loss):raise ValueError('Nonfinite loss')
        opt.zero_grad(set_to_none=True);loss.backward();torch.nn.utils.clip_grad_norm_(model.parameters(),5.);opt.step()
        if step%100==0:history.append({'step':step,'loss':float(loss.detach().cpu())})
    torch.cuda.synchronize();train_s=time.perf_counter()-start
    scores,speed=predict(model,tune,xs,mean,std,repeats=3)
    ck={'state_dict':{k:v.detach().cpu() for k,v in model.state_dict().items()},'mean':mean,'std':std,'spec':spec,'seed':seed}
    torch.save(ck,folder/'checkpoint.pt')
    rec={'spec':spec,'seed':seed,'train_s':train_s,'parameters':sum(p.numel() for p in model.parameters()),
         'peak_allocated_bytes':torch.cuda.max_memory_allocated(),'peak_reserved_bytes':torch.cuda.max_memory_reserved(),
         'positive_weight':weight,'history':history,'speed':speed,'checkpoint_sha256':sha(folder/'checkpoint.pt'),
         'train_originals':sorted({i['original'] for i in train}),'selection_originals':sorted({i['original'] for i in tune})}
    dump(folder/'receipt.json',rec);np.savez_compressed(folder/'scores.npz',**scores)
    del model,prepared,opt;torch.cuda.empty_cache()
    return scores,rec

def valid_spec(s,cfg):
    allowed={'features','width','dilations','lr','positive_cap','loss','steps','rationale'}
    if not isinstance(s,dict) or not set(s)<=allowed:return None
    try:
        if s['features'] not in FEATURE_SETS or s['width'] not in [8,16,32]:return None
        if s['dilations'] not in [[],[1,2],[1,2,4],[1,2,4,8]]:return None
        if s['loss'] not in ['bce','focal'] or s['positive_cap'] not in [1,2,4,8,16]:return None
        if not .0001<=float(s['lr'])<=.003 or not 200<=int(s['steps'])<=cfg['max_steps']:return None
        return dict(s,lr=float(s['lr']),steps=int(s['steps']))
    except (KeyError,TypeError,ValueError):return None

def base_specs(cfg):
    return [dict(features=f,width=16,dilations=[1,2,4],lr=.001,positive_cap=p,loss=l,steps=cfg['initial_steps'],rationale=why)
            for f,p,l,why in [
                ('difference',8,'bce','Cheap CPU-feature baseline; GPU head'),
                ('structure_difference',4,'bce','Compact attention summaries may preserve precision with lower head cost'),
                ('embedding_difference',4,'bce','Embedding plus changes baseline'),
                ('attention_difference',4,'bce','Attention relation contribution'),
                ('embedding_attention_difference',4,'bce','Full-feature ablation'),
                ('structure_difference',1,'bce','Lower positive weighting to reduce false positives'),
                ('structure_difference',2,'focal','Focal reweighting adapted hypothesis; no guarantee of precision'),
                ('embedding_difference',2,'focal','Focal with embedding control')]]

def candidate_rank(row,cfg):
    m=row['selection']['micro']['3'];v=row['speed']['cached_head_rtf']
    ok=m['precision']>=cfg['precision_floor'] and m['recall']>=cfg['recall_floor'] and v<=cfg['head_rtf_ceiling']
    return (ok, m['f1'] if ok else m['precision']*min(1.,m['recall']/cfg['recall_floor']),-v)

def research_prompt(rows, cfg):
    compact=[{'id':r['id'],'spec':r['spec'],'metrics':r['selection']['micro'],'speed':r['speed'],'parameters':r['parameters']} for r in rows]
    return ('Continue this research conversation. Retain prior hypotheses and outcomes. Do not call tools, read files, relabel references, or access test/final sets. '
            'Respond JSON only with keys context (cumulative concise memory), candidates (at most 4), observations (list), rejected (list). '
            'We search on 8 TRAIN-internal originals, fit on other22, reserve validation16 for single frozen audit; references are unreviewed AI. '
            'Do not optimize F1 alone. Proposed exploratory gates P>=0.6/R>=0.4 at +/-3s and cached head RTF<=0.1. Full pipeline latency is NOT measured. '
            'Prioritize feature ablation, compact temporal context, reduced positive weight and focal-vs-BCE. Only choose allowed exact fields: '
            'features one of '+json.dumps(list(FEATURE_SETS))+'; width 8/16/32; dilations []/[1,2]/[1,2,4]/[1,2,4,8]; '
            'lr 0.0001..0.003; positive_cap 1/2/4/8/16; loss bce/focal; steps 200..1200; rationale string. '
            'No new encoder model or API, no token brute force. Novel hypotheses must be labelled proposed not proven. '
            'Original idea sources: https://arxiv.org/abs/1803.01271 and https://arxiv.org/abs/1708.02002 ; abstracts read, not full reproductions. '
            'Do not invent citations or claim a literature search you did not do. Current observations: '+json.dumps(compact))

def docs(out,rows,cfg,phase,extra=None):
    summary=read(out/'protocol.json');best=max(rows,key=lambda r:candidate_rank(r,cfg)) if rows else None
    body=f'''# 정밀도와 속도를 함께 제한하면 어떤 S1 후보가 남는가

![자동 연구 흐름](figures/flow.svg)

**그림 1.** 기존 특징을 재사용하고 TRAIN 내부에서 탐색한 뒤 선택을 고정하여 별도 검증한다. 운영 승격은 별도 판단이다.

| 항목 | 내용 |
|---|---|
| 작성 · 상태 | 장효준 요청 · 2026-10-26 · {phase}, 팀 결정 전 |
| Jira | S15P31E109-193 · 대표 Story S15P31E109-31 · Epic S1 |
| 질문 | 로컬 8GB GPU에서 정밀도·재현율·속도 조건을 함께 만족하는 경계 검출 후보가 있는가 |
| 대상 | AI50 중 TRAIN 30원본과 검증16원본, 기존 test4원본 제외 |
| 정답 성격 | D 기계·AI 참조, 미검수 · index.csv 값 unreviewed_ai_only |
| 평가 층 | 후보 위치, 의미 판독 정확도가 아님 |
| 판독 주체 | 고정 인코더의 기존 캐시와 새 로컬 temporal head; agy는 연구 조언·문맥 연속성 검사 |
| 매칭 · 허용 오차 | 일대일 최대 수 매칭 · ±1·3·5초, 주 조건 ±3초 |
| 예산 | 07:00 KST 이전 종료, 최대24후보·agy12회, API직접호출0·RunPod0 |
| 기준선 · 상한 | 차분 temporal head 기준선, 상한 미측정 |
| 개발 · 평가 분할 | TRAIN22원본 학습/8원본 탐색, 검증16원본은 선택고정 후1회 감사; test4·최종평가 제외 |
| 코드 · 자료 | 실행 HEAD {summary['git_head']}, 미커밋 변경 포함; protocol.json source_sha256·inputs 및 후보별 receipt 참조 |
| 모델 · 비용 | agy 요청 gemini-3.8-flash-medium, 실제 보고 모델·사용량은 agy 아래 audit.json; 미보고는 unknown/미측정. API직접호출0 |

## 요약

쉽게 말하면: 작은 모델 후보를 로컬에서 비교하고, 같은 agy 대화가 결과를 이어받아 다음 실험을 제안한다. 점수만으로 운영 모델을 바꾸지 않으며, 캐시 처리 속도를 전체 영상 처리 속도로 주장하지 않는다.

현재 완료 후보 {len(rows)}개. 상태 {phase}. 탐색 기준은 에이전트 제안 P60%·R40%·head RTF0.1 이하이며 사용자 확정 성능 기준이 아니다.

## 1. 질문과 범위

정밀도·속도·짧은 사건 누락을 함께 살핀다. 기존 라벨과 원본·과거 보고서는 변경하지 않는다. 임베딩/attention 재추출, 원본 test4 및 독립 최종평가는 이번 탐색에서 제외한다.

## 2. 정답 자료

미검수 AI 라벨만 사용한다. 원본 해시로 학습/탐색/감사를 분리한다. TRAIN은 단일 수집그룹이어서 내부 분할은 수집 환경 일반화의 증거가 아니다. 경계는 기존 eligible_boundaries와 지원 마스크를 유지한다.

## 3. 방법과 비교 대상

차분, 임베딩, attention관계, attention요약의 추가·제거 비교. temporal head의 폭/문맥/양성가중치와 BCE/focal을 제한된 후보군 안에서 변경한다. TCN 원문 https://arxiv.org/abs/1803.01271 및 focal 원문 https://arxiv.org/abs/1708.02002 의 초록을 확인한 아이디어 적용이며 논문 재현이 아니다. agy 제안은 원문 증거 없이 검증된 방법으로 등록하지 않는다.

## 4. 측정 방법

P=TP/(TP+FP), R=TP/(TP+FN), F1=2TP/(2TP+FP+FN). 기존 정렬 매칭과 독립 Hungarian 매칭을 최종 검증에서 대조한다. FP/분은 1fps 유효 관측 수/60을 분모로 쓰며 전체 영상 길이와 구분한다. 3초 이하 참조 구간의 경계 누락도 기록한다. head속도는 정규화·전송·추론·회수를 포함한 warm cache 반복3회이며 디코딩/인코더/파일IO는 제외한다. 오프라인 비인과 문맥이다.

## 5. 결과

| 후보 | 특징 | P ±3초 | R ±3초 | F1 ±3초 | cached head RTF | 반복 수 · 범위 |
|---|---|---:|---:|---:|---:|---|
'''
    for r in rows:
        m=r['selection']['micro']['3']
        body+=f"| {r['id']} | {r['spec']['features']} | {m['precision']:.4f} | {m['recall']:.4f} | {m['f1']:.4f} | {r['speed']['cached_head_rtf']:.6f} | 탐색 seed 1개, 반복 검증 별도 |\n"
    if not rows:body+='| 미실행 | 없음 | 미측정 | 미측정 | 미측정 | 미측정 | 0회 |\n'
    body+='''
탐색 자료를 반복해서 사용하므로 이 표는 비편향 성능 추정이 아니다. 검증16원본 감사 및 반복seed 결과는 audit.json에 별도 보존한다. 전체 pipeline RTF가 미측정이므로 자동 운영 승격은 없다.

## 6. 무엇을 놓쳤나 (사례)

| 영상 | 시각 | 사건 | 결과 | 원인 분류 | 설명 |
|---|---|---|---|---|---|
'''
    cases=best['selection']['per_clip'] if best else []
    for case in cases[:5]:
        stamps=', '.join(map(str,case['missed_s'][:3])) or '없음'
        body+=f"| {case['id'][:12]} | {stamps}초 | AI 참조 경계 | 놓침 | 기타 | 원인 미판정, 결과만 기록; 사람 검수 아님 |\n"
    if not cases:body+='| 미실행 | 해당 없음 | 해당 없음 | 미측정 | 기타 | 설계 단계라 사례 없음 |\n'
    body+='''
## 7. 다음 단계에 주는 것 (제안)

방법별 후보·가중치·제거 가능한 특징과 실측 메모리를 기록한다. precision/recall 조건 미달은 후보 보관이며 챔피언 승격이 아니다. 학습·추론 환경은 기존 venv 재사용, 새 라이브러리 설치 없음. 전체 인코더 포함 속도와 사람 검수 확인 후에만 운영 채택을 논의한다.

## 8. 한계

미검수 AI 참조·작은 내부탐색셋·반복 선택 편향·단일seed 탐색·과거에 노출된 AI50 자료. 짧은 사건의 경계 점수는 사건 의미 정확도가 아니다. agy 원문 이미지 관찰은 문맥 연속성 검증이며 독립 정답 생성이나 품질 향상 입증이 아니다. 사용량 미보고를0으로 쓰지 않는다.

## 9. 재현

저장소 루트에서 기존 attention runtime의 python으로 이 실험 run.py --run 새이름 실행. config.yaml과 protocol.json, source/ 및 trial별 checkpoint.pt·receipt.json·scores.npz 참조. STOP 파일 생성 시 다음 안전 경계에서 중단. 07시까지 다음 후보가 끝날 수 없으면 조기 종료한다.

## 10. 정정 이력

| 날짜 | 바꾼 곳 | 이유 | 수치·판단 영향 |
|---|---|---|---|
| 2026-10-26 | 신규 작성 | 야간 자동 연구 | 과거 결과 변경 없음 |
'''
    if extra:body+='\n실행 상태 부연: '+json.dumps(extra,ensure_ascii=False)+'\n'
    # Current shared checker marks metadata only directly after the title.
    # Renderer promotes the first SVG below it into the title-wide visual slot.
    image='![자동 연구 흐름](figures/flow.svg)\n\n**그림 1.** 기존 특징을 재사용하고 TRAIN 내부에서 탐색한 뒤 선택을 고정하여 별도 검증한다. 운영 승격은 별도 판단이다.\n\n'
    body=body.replace(image,'',1).replace('\n## 요약','\n'+image+'## 요약',1)
    (out/'report.md').write_text(body,encoding='utf-8')
    flow=out/'figures/flow.svg';flow.parent.mkdir(exist_ok=True)
    labels=['입력·분할 고정','로컬 후보 실행','정밀도·속도 비교','agy 문맥 유지','선택고정·별도감사']
    nodes=[]
    for j,label in enumerate(labels):
        x=20+j*220
        nodes.append(f'<g data-step="{j+1}" data-label="{label}"><rect x="{x}" y="25" width="195" height="75" rx="8" fill="white" stroke="#8050b9"/><text x="{x+97}" y="68" text-anchor="middle" font-size="17">{label}</text>'+(f'<path class="flow-line" d="M{x+195} 62H{x+220}" stroke="#8050b9" marker-end="url(#r193-arrow)"/>' if j<4 else '')+'</g>')
    flow.write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1120 125" font-family="Pretendard,sans-serif"><title>제약을 둔 자동 연구</title><desc>입력을 고정해 후보를 비교하고 선택 고정 후 별도로 검증한다</desc><defs><marker id="r193-arrow" markerWidth="8" markerHeight="8" refX="7" refY="3" orient="auto"><path d="M0 0L7 3L0 6" fill="#8050b9"/></marker></defs>'+''.join(nodes)+'</svg>',encoding='utf-8')
    for cmd in [['node','tools/reports/md_report/check.js',str(out/'report.md'),'--strict'],['node','tools/reports/md_report/build.js',str(out/'report.md'),'--html']]:
        p=subprocess.run(cmd,cwd=R,capture_output=True,text=True,encoding='utf-8',errors='replace')
        (out/('doc-check.log' if 'check.js' in cmd[1] else 'doc-build.log')).write_text(p.stdout+p.stderr,encoding='utf-8')
        if p.returncode:raise RuntimeError('Report validation/build failed; inspect doc logs')

def verify(items,scores,selected):
    m=metric(items,scores,selected['threshold'],selected['nms_s'])
    for row in m['per_clip']:
        p=np.asarray(row['predictions_s']);r=np.asarray(row['references_s'])
        for t in [1,3,5]:
            if len(p) and len(r):
                costs=(np.abs(p[:,None]-r[None,:])>t).astype(float)
                a,b=linear_sum_assignment(costs);tp=int(np.sum(costs[a,b]==0))
            else:tp=0
            assert tp==row['metrics'][str(t)]['tp']
    return {'status':'PASS','method':'independent scipy Hungarian cardinality vs sorted matcher','clips':len(items)}

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',required=True);ap.add_argument('--smoke',action='store_true');args=ap.parse_args()
    cfg=read(H/'config.yaml');deadline=datetime.fromisoformat(cfg['deadline']).timestamp()
    out=H/'runs'/args.run;out.mkdir(parents=True,exist_ok=False)
    rows=[];start=time.time();lock=H/'active.lock';fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY);os.write(fd,str(os.getpid()).encode());os.close(fd)
    try:
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000001)
        assert time.time()<deadline-120,'Deadline already reached'
        assert torch.cuda.is_available();torch.set_num_threads(4)
        torch.cuda.set_per_process_memory_fraction(cfg['max_vram_fraction'])
        torch.backends.cudnn.benchmark=False;torch.backends.cudnn.deterministic=True
        # Read exact prescribed env keys; never log key values or pass them to agy.
        values={}
        for line in (R.parent/'.env').read_text('utf-8-sig').splitlines():
            k,sep,v=line.partition('=')
            if sep and k.strip() in ['GEMINI_API_KEY','GEMINI_MODEL','GEMINI_THINKING_LEVEL']:values[k.strip()]=v.strip().strip('\"').strip("'")
        assert values.get('GEMINI_MODEL')=='gemini-3.8-flash' and values.get('GEMINI_THINKING_LEVEL')=='medium'
        assert values.get('GEMINI_API_KEY');del values
        train,tune,audit,inputs,groups=load_data()
        src=out/'source';src.mkdir()
        files=[H/'run.py',H/'agy_context.py',H/'video_context.py',H/'test_contracts.py',H/'config.yaml',OLD/'ai50_model.py',OLD/'ai50_evaluate.py']
        for p in files:shutil.copyfile(p,src/p.name)
        protocol={'started_at':now(),'deadline':cfg['deadline'],'config':cfg,'inputs':inputs,
                  'source_sha256':{str(p.relative_to(R)):sha(p) for p in files},
                  'dataset_sha256':sha(DATA/'data/dataset.json'),'reference_status':'unreviewed_ai_only',
                  'train_originals':sorted({i['original'] for i in train}),'search_originals':sorted({i['original'] for i in tune}),
                  'reserved_audit_originals':groups['validation'],'test4_evaluated':False,'final_set_evaluated':False,
                  'git_head':subprocess.check_output(['git','rev-parse','HEAD'],cwd=R,text=True).strip(),
                  'git_dirty_paths':subprocess.check_output(['git','status','--porcelain'],cwd=R,text=True).splitlines(),
                  'gpu':torch.cuda.get_device_name(0),'torch':torch.__version__,'python':sys.version,
                  'cached_encoder':read(A/'gemma-encoder-validation.json')['actual_encoder'],
                  'encoder_extraction_this_run':False,'authorization':'user explicitly requested local5060 model research plus agy context, no paid API',
                  'direct_api_calls':0,'usage':'per-call agy/audit.json; unreported remains unmeasured'}
        dump(out/'protocol.json',protocol)
        docs(out,rows,cfg,'준비 중')
        queue=base_specs(cfg);seen=set();advisor=Conversation(out/'agy','research',cfg)
        rounds=0;stale=0;best_key=None;agy_error=None
        dump(out/'methods.json',{'status':'hypotheses_not_adopted','source_urls':cfg['method_sources'],
                                'initial_candidates':queue,'scope':'bounded explicit candidate space, no arbitrary autonomous code generation'})
        limit=2 if args.smoke else cfg['max_trials']
        for index in range(limit):
            if (H/'STOP').exists() or time.time()>deadline-300:break
            while queue:
                spec=valid_spec(queue.pop(0),cfg)
                if spec is None:continue
                ident=json.dumps({k:v for k,v in spec.items() if k!='rationale'},sort_keys=True)
                if ident not in seen:seen.add(ident);break
            else:break
            trial_id=f'trial{index+1:03d}';folder=out/'trials'/trial_id
            dump(out/'progress.json',{'state':'training','trial':trial_id,'completed':len(rows),'at':now(),'deadline':cfg['deadline']})
            try:
                scores,rec=fit(train,tune,spec,cfg['seeds'][0],folder,cfg,deadline)
                selection=choose(tune,scores,cfg)
                row={'id':trial_id,'spec':spec,'selection':selection,**{k:rec[k] for k in ['speed','train_s','parameters','peak_allocated_bytes']}}
                rows.append(row);dump(folder/'selection.json',selection);dump(out/'results.json',{'phase':'search','rows':rows})
                docs(out,rows,cfg,'탐색 중')
                print(trial_id,spec['features'],selection['micro']['3'],rec['speed'],flush=True)
            except TimeoutError:raise
            except Exception:
                dump(folder/'failure.json',{'at':now(),'traceback':traceback.format_exc(),'spec':spec});torch.cuda.empty_cache()
                continue
            if len(rows)%4==0 and not args.smoke:
                current=max(candidate_rank(r,cfg) for r in rows)
                stale=stale+1 if best_key is not None and current<=best_key else 0;best_key=current
                if stale>=cfg['patience_rounds']:break
                if rounds<cfg['max_agy_calls']-3 and not agy_error:
                    try:
                        obj,receipt=advisor.call(research_prompt(rows,cfg),deadline);rounds+=1
                        new=[s for s in obj.get('candidates',[]) if valid_spec(s,cfg)]
                        queue.extend(new)
                        dump(out/'methods.json',{'status':'proposals_not_adopted','source_urls':cfg['method_sources'],
                                                  'last_context':obj.get('context'),'proposed_candidates':new,'at':now()})
                    except Exception as e:
                        agy_error=str(e);dump(out/'agy_failure.json',{'error':agy_error,'at':now(),'fallback':'continue finite local queue only, no API'})
                if not queue:
                    top=max(rows,key=lambda r:candidate_rank(r,cfg))['spec']
                    for cap in [1,2,4]:
                        queue.append(dict(top,positive_cap=cap,steps=min(cfg['max_steps'],top['steps']*2),rationale='bounded refinement of observed best hypothesis'))
        assert rows,'No successful candidates'
        champion=max(rows,key=lambda r:candidate_rank(r,cfg));baseline=rows[0]
        freeze={'at':now(),'champion':champion,'baseline_id':baseline['id'],'selection_scope':'TRAIN internal only','audit_not_yet_evaluated':True,
                'promotion_allowed':False,'reason':'AI-reference exploration; full pipeline speed and human validation missing'}
        dump(out/'selection_freeze.json',freeze)
        audits={};verification=[]
        for row in {r['id']:r for r in [baseline,champion]}.values():
            ck=torch.load(out/'trials'/row['id']/'checkpoint.pt',map_location='cpu',weights_only=False)
            model=Head(len(ck['mean']),row['spec']).cuda();model.load_state_dict(ck['state_dict'])
            scores,speed=predict(model,audit,matrices(audit,row['spec']['features']),ck['mean'],ck['std'],repeats=3)
            m=metric(audit,scores,row['selection']['threshold'],row['selection']['nms_s'])
            verification.append(verify(audit,scores,row['selection']))
            audits[row['id']]={'metrics':m,'speed':speed};np.savez_compressed(out/f"audit_{row['id']}_scores.npz",**scores)
            del model;torch.cuda.empty_cache()
        dump(out/'audit.json',{'frozen_at':freeze['at'],'results':audits,'reference_status':'unreviewed_ai_only','audit_used_to_adapt':False})
        repetitions=[]
        for seed in cfg['seeds'][1:]:
            if time.time()>deadline-300 or args.smoke or (H/'STOP').exists():break
            scores,rec=fit(train,tune,champion['spec'],seed,out/'replicates'/f'seed{seed}',cfg,deadline)
            repetitions.append({'seed':seed,'search_metrics_fixed_policy':metric(tune,scores,champion['selection']['threshold'],champion['selection']['nms_s']),'receipt':rec})
        dump(out/'replicates.json',repetitions)
        for path,digest in protocol['source_sha256'].items():assert sha(R/path)==digest,'Source changed during run'
        dump(out/'verification.json',{'status':'PASS','matcher':verification,'test4_evaluated':False,'source_unchanged':True,
                                     'no_api_fallback':True,'normalization_fit_on_training_only':True})
        complete={'at':now(),'status':'COMPLETE','trials':len(rows),'agy_research_turns':rounds,'agy_error':agy_error,
                  'elapsed_s':time.time()-start,'champion_id':champion['id'],'promotion_allowed':False,
                  'reason':'search/audit only; no independent human GT or full pipeline timing', 'paid_api_calls':0,'runpod_calls':0}
        dump(out/'completion.json',complete);docs(out,rows,cfg,'탐색·감사 완료, 운영 승격 없음',complete)
        dump(out/'progress.json',complete)
    except Exception:
        dump(out/'failure.json',{'at':now(),'status':'FAILED','traceback':traceback.format_exc(),'completed_trials':len(rows)})
        raise
    finally:
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000000)
        lock.unlink(missing_ok=True)

if __name__=='__main__':main()
