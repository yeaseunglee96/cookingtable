"""Summarize preserved raw evidence, never alter measured receipts."""
import csv
import json
from pathlib import Path
import sys
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import run as r

def main():
    out=r.H/'runs/night_v1';complete=r.read(out/'completion.json');rows=r.read(out/'results.json')['rows']
    audit=r.read(out/'audit.json');speed=r.read(out/'speed_probe.json');repeat=r.read(out/'replicates.json')
    audits=[]
    for p in r.H.glob('**/audit.json'):
        d=r.read(p)
        if 'conversation_id' in d:audits.append(dict(path=str(p.relative_to(r.H)),**d))
    usage={'calls':len(audits),'reported_total_tokens':sum((d.get('usage') or {}).get('total_tokens',0) for d in audits),
           'cache_read_tokens_reported_separately':sum((d.get('usage') or {}).get('cache_read_tokens',0) for d in audits),
           'actual_model':'unknown: CLI receipts did not report model identity',
           'limit_type':'pre-call reserve and post-call measurement; one turn can exceed estimate',
           'requested_reported_total_limit':r.read(r.H/'config.yaml')['max_agy_reported_tokens'],
           'direct_api_calls':0,'runpod_calls':0,'receipts':audits}
    r.dump(out/'usage_summary.json',usage)
    registry=[]
    for row in rows:
        registry.append({'trial':row['id'],'spec':row['spec'],'status':'baseline_retained_for_research' if row['id']=='trial001' else 'tested_not_selected',
                         'operational_adoption':False,'selection_metrics':row['selection']['micro'],
                         'basis':'TRAIN-internal exploration only; independent audit did not reach proposed precision floor'})
    r.dump(out/'method_registry.json',{'jira':'S15P31E109-193','sources':r.read(r.H/'config.yaml')['method_sources'],
                                     'methods':registry,'recommendation':'hold operational adoption; prefer cheap baseline for next controlled experiments'})
    tab=[]
    for row in rows:
        m=row['selection']['micro']['3'];tab.append({'stage':'train_internal_search','trial':row['id'],'features':row['spec']['features'],
            **m,'cached_head_rtf':row['speed']['cached_head_rtf'],'parameters':row['parameters'],
            'peak_allocated_mib':row['peak_allocated_bytes']/2**20,'train_s':row['train_s']})
    with (out/'benchmark.csv').open('w',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(tab[0]));w.writeheader();w.writerows(tab)
    sys.path.insert(0,str(r.R/'tools/reports'));import benchmark_style as style
    style.apply();plt.rcParams.update({'font.family':['Pretendard','DejaVu Sans'],'svg.fonttype':'none'})
    fig,ax=plt.subplots(figsize=style.FIGSIZE['full'])
    for row in rows:
        m=row['selection']['micro']['3'];primary=row['id']=='trial001'
        ax.scatter(100*m['recall'],100*m['precision'],s=55,color=style.COLORS['primary'] if primary else style.COLORS['baseline'])
        ax.annotate(row['id'][-3:],(100*m['recall'],100*m['precision']),xytext=(3,3),textcoords='offset points',fontsize=7)
    ax.axhline(60,color='#8050b9',linestyle='--',linewidth=.7);ax.axvline(40,color='#8050b9',linestyle='--',linewidth=.7)
    ax.set(xlabel='Recall at +/-3 s (%)',ylabel='Precision at +/-3 s (%)',xlim=(35,80),ylim=(58,66))
    fig.tight_layout();fig.savefig(out/'figures/precision_recall.svg');plt.close(fig)
    # Rebuild manuscript from the canonical generator and append measured audit evidence.
    cfg=r.read(r.H/'config.yaml');r.docs(out,rows,cfg,'1차 루프 완료, 운영 채택 보류',complete)
    body=(out/'report.md').read_text('utf-8')
    extra='''### 선택 고정 후 별도 감사

내부 탐색에서 선택된 후보는 기준선 trial001과 동일하다. 다른 후보가 기준선을 개선했다고 확인되지 않았다. 기존 validation16원본은 과거 실험에도 노출된 자료이며 독립 최종평가가 아니다.

| 허용오차 | Precision | Recall | F1 | 반복 수 · 범위 |
|---|---:|---:|---:|---|
'''
    m=audit['results']['trial001']['metrics']
    for t in ['1','3','5']:
        v=m['micro'][t];extra+=f"| ±{t}초 | {v['precision']:.4f} | {v['recall']:.4f} | {v['f1']:.4f} | 고정 seed104, 감사1회 |\n"
    values=[rows[0]['selection']['micro']['3']]+[x['search_metrics_fixed_policy']['micro']['3'] for x in repeat]
    extra+='\nTRAIN 내부 고정 정책 seed104·205·306 반복: '+', '.join(f"{k} {min(x[k] for x in values):.4f}~{max(x[k] for x in values):.4f}" for k in ['precision','recall','f1'])+'. 감사 자료를 보고 재조정하지 않았다.\n'
    extra+=f"\n감사±3초 precision {m['micro']['3']['precision']:.4f}는 제안한0.60 미달이다. 짧은 참조 구간 경계 누락률은 {m['short_omission_rate']:.4f}이며 독립 사람 검수 결과가 아니다. **운영 채택 보류**.\n"
    extra+='''
### 실제 파일에서 시작한 차분 기준선 속도

| TRAIN 클립 길이(초) | 디코딩(초) | 차분(초) | GPU head(초) | 전체 RTF | 반복 수 · 범위 |
|---:|---:|---:|---:|---:|---|
'''
    for x in speed['rows']:
        extra+=f"| {x['duration_s']:.2f} | {x['decode_s']:.3f} | {x['difference_extraction_s']:.3f} | {x['head_s']:.4f} | {x['rtf']:.4f} | 길이별1클립·각1회 |\n"
    extra+=f"\n길이 가중 RTF {speed['weighted_rtf']:.4f}. 짧은·중간·긴 TRAIN 클립3개, 로컬 파일 읽기·디코딩·1fps45차분·정규화·GPUhead·NMS 포함. 시작시 모델 로드·네트워크·업로드·의미 판독·다른 특징군은 제외한다. 기존 캐시와 시각·차분값 재현 검증 {speed['all_cache_compatible']}. 이3편으로 전체 영상 분포의 속도를 보장하지 않는다.\n"
    extra+='\n![내부 탐색 precision·recall](figures/precision_recall.svg)\n\n**그림 2.** TRAIN 내부 탐색의 precision·recall, ±3초 단위%. 점선은 에이전트 제안 탐색조건이며 운영 합격선이 아니다.\n'
    extra+=f"\n### 문맥·호출 비용\n\n텍스트 회상2회, 영상문맥3회, 연구 조언2회로 총 {usage['calls']}회. 보고 total_tokens {usage['reported_total_tokens']}, cache_read_tokens 별도 {usage['cache_read_tokens_reported_separately']}. 호출전 예상여유 방식의240000 한도보다 실제값이 {max(0,usage['reported_total_tokens']-240000)} 많아졌으며 이후 호출을 중단했다. 문맥 유지가 항상 토큰절감은 아니다. 실제 모델 식별자는 미보고이므로 unknown 유지. API 직접호출0·RunPod0.\n"
    extra+='\n### 설치·추가·제거 판단\n\n신규 설치0: 기존 torch/CUDA·NumPy·SciPy·OpenCV·Pillow·agy로 실행 가능. 추가할 것은 입력/설정/코드해시·동일대화ID·단계별시간·precision/recall제약·실패/후보등록·사용량 한도다. 이번 비교에서 임베딩/attention의 추가비용을 정당화하는 개선은 확인하지 못했다. 따라서 이 경계 검출 후보 경로에서는 추가를 보류하되, 기존 가중치·파일·라이브러리나 다른 S2/S3 용도를 삭제·기각하지 않는다.\n'
    body=body.replace('## 6. 무엇을 놓쳤나 (사례)',extra+'\n## 6. 무엇을 놓쳤나 (사례)',1)
    body=body.replace('전체 pipeline RTF가 미측정이므로 자동 운영 승격은 없다.','다른 특징군·의미 판독을 포함한 전체 서비스 RTF는 미측정이고, 차분 기준선의 제한된 파일-입력 속도만 별도 측정했다. 자동 운영 승격은 없다.')
    body=body.replace('전체 인코더 포함 속도와 사람 검수 확인 후에만 운영 채택을 논의한다.','사람 검수 자료의 정밀도와 전체 서비스 속도 확인 후에만 운영 채택을 논의한다.')
    (out/'report.md').write_text(body,encoding='utf-8')
    decision=r.R/'research/decisions/20261026_S15P31E109-193_local_research.md'
    decision.write_text(body.replace('# 정밀도와 속도를 함께 제한하면 어떤 S1 후보가 남는가','# 로컬 자동 연구의 첫 후보를 운영에 채택할 수 있는가',1).replace('](figures/','](../../'+str(out.relative_to(r.R)).replace('\\','/')+'/figures/'),encoding='utf-8')
    print(json.dumps({'usage':{k:v for k,v in usage.items() if k!='receipts'},'speed_rtf':speed['weighted_rtf'],'audit3':m['micro']['3']},ensure_ascii=False))

if __name__=='__main__':main()
