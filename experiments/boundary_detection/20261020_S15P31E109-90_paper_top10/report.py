"""Publish completed, independently checked results and an offline timeline viewer."""
import argparse
from collections import defaultdict
import csv
from datetime import datetime,timezone
from html import escape
import json
from pathlib import Path
import zipfile
import numpy as np
from prepare import HERE,ROOT,sha,dump
from run import match,metric,table

NAMES={
    'gray_adjacent':'인접 흑백 차분','hsv_full':'전체 HSV 차분','hsv_center_proxy':'중앙 HSV 차분',
    'lab_tw5':'Lab 전후 5초','hsv_tw5':'HSV 전후 5초','dino_foote_novelty':'DINO · Foote novelty',
    'dino_kts_linear':'DINO · KTS 선형','dino_bottomup_l2':'DINO · Bottom-up L2',
    'dino_pelt_l2_budget':'DINO · PELT L2','dino_pelt_rbf_budget':'DINO · PELT RBF'}


def read_csv(path):
    return list(csv.DictReader(Path(path).open(encoding='utf-8-sig')))


def percent(value):
    return f'{float(value)*100:.1f}%'


def main(run_id):
    out=HERE/'runs'/run_id
    frozen=json.loads((out/'protocol.json').read_text(encoding='utf-8'))
    cfg=frozen['config']
    independent=json.loads((out/'independent_validation.json').read_text(encoding='utf-8'))
    feature=json.loads((out/'feature_validation.json').read_text(encoding='utf-8'))
    optimizer=json.loads((out/'independent_optimizer_validation.json').read_text(encoding='utf-8'))
    assert independent['status']==feature['status']==optimizer['status']=='passed'
    predictions=json.loads((out/'predictions.json').read_text(encoding='utf-8'))
    aggregate=read_csv(out/'aggregate_scores.csv')
    rows=read_csv(out/'per_video_scores.csv')
    for row in aggregate+rows:
        for key in list(row):
            if key not in ('method','video_id','source_group') and row[key]!='':
                row[key]=float(row[key])
    base=ROOT/cfg['reference_run']
    historical=json.loads((base/'predictions.json').read_text(encoding='utf-8'))
    controls=[]
    for item in frozen['inputs']:
        ident=item['id'];refs=[b['time_s'] for b in item['boundaries']]
        for method in cfg['paper_methods']:
            for budget in cfg['candidate_budgets_per_minute']:
                pred=predictions[ident][method][str(budget)]
                k=len(pred)
                hsv=historical[ident]['hsv_full'][str(budget)][:k]
                uniform=np.linspace(0,item['duration_s'],k+2)[1:-1].tolist()
                for tol in (.5,1):
                    for control,values in [('paper',pred),('hsv_same_count',hsv),('uniform_same_count',uniform)]:
                        counts=metric(len(match(values,refs,tol)),len(values),len(refs))
                        controls.append(dict(video_id=ident,paper_method=method,budget_per_minute=budget,
                                             tolerance_s=tol,control=control,**counts))
    table(out/'same_count_controls.csv',controls)
    # Paired resampling of known source groups; no per-frame independence claim.
    primary=[r for r in rows if r['budget_per_minute']==cfg['primary_budget_per_minute'] and r['tolerance_s']==1]
    groups=sorted(set(r['source_group'] for r in primary))
    method_order=cfg['baseline_methods']+cfg['paper_methods']
    cluster={}
    for method in method_order:
        cluster[method]=np.array([[sum(r[k] for r in primary if r['method']==method and r['source_group']==group)
                                   for k in ('tp','n_pred','n_ref')] for group in groups])
    rng=np.random.default_rng(10990)
    selection=rng.integers(0,len(groups),size=(2000,len(groups)))
    baseline=cluster['hsv_full'][selection].sum(1)
    bf=2*baseline[:,0]/(baseline[:,1]+baseline[:,2])
    paired=[]
    for method in method_order:
        a=cluster[method][selection].sum(1)
        delta=2*a[:,0]/(a[:,1]+a[:,2])-bf
        paired.append(dict(method=method,source_groups=len(groups),resamples=2000,
                           f1_delta_vs_hsv_ci_low=float(np.quantile(delta,.025)),
                           f1_delta_vs_hsv_ci_high=float(np.quantile(delta,.975))))
    table(out/'paired_group_bootstrap.csv',paired)
    main_rows=[r for r in aggregate if r['budget_per_minute']==cfg['primary_budget_per_minute'] and r['tolerance_s']==1]
    ranked=sorted(main_rows,key=lambda r:-r['f1'])
    lookup={(r['method'],r['budget_per_minute'],r['tolerance_s']):r for r in aggregate}
    lines=['# 논문 기반 5방식 + 차분 5방식: 32편 비교 결과','',
           '**32편·451구간·419경계·분당 후보 6개 상한·±1초·최대 일대일 매칭** 기준이다. 사람 분할과 원래 라벨을 보존했다. 고지혁의 구현 재현이 아니라 사용자의 후속 지시에 따른 논문 기반 대체 비교다.','',
           '| 방법 | 실제 후보 | Precision | Recall | F1 | 영상 macro F1 | FP/분 | ±0.5초 F1 | ±5초 F1(보조) |',
           '|---|---:|---:|---:|---:|---:|---:|---:|---:|']
    for r in ranked:
        m=r['method']
        lines.append(f"| {NAMES[m]} | {int(r['n_pred'])} | {percent(r['precision'])} | {percent(r['recall'])} | {percent(r['f1'])} | {percent(r['video_macro_f1'])} | {r['fp_per_minute']:.2f} | {percent(lookup[(m,6,.5)]['f1'])} | {percent(lookup[(m,6,5)]['f1'])} |")
    lines+=['','## 해석과 판정','',
            f"관측 최고 F1은 {NAMES[ranked[0]['method']]}의 {percent(ranked[0]['f1'])}다. 이 순위는 현재 개발 코호트의 관측값이며 최종 일반화 우승을 뜻하지 않는다. 전체 HSV 기준 F1은 {percent(lookup[('hsv_full',6,1)]['f1'])}다.",
            '', '후보를 늘리거나 ±5초를 허용하여 높아진 recall만으로 개선을 선언하지 않는다. precision·recall·FP/분·같은 실제 후보 수 기준선을 함께 본다. PELT는 개수 점프 때문에 상한보다 적게 출력할 수 있으며 `same_count_controls.csv`에 영상별 실제 개수를 맞춘 HSV·균일 비교를 보관했다.',
            '', '판정은 **비교 실행 완료·제품 채택 판단 보류**다. 최종 행동 판독과 실제 LLM 입력량을 측정하지 않았으므로 이 경계 F1만으로 전체 영상 LLM 처리보다 유리하다고 결론 내리지 않는다.']
    best_paper=max((r for r in main_rows if r['method'] in cfg['paper_methods']),key=lambda r:r['f1'])
    lines+=['','## 실제 후보 수를 맞춘 확인','',
            f"논문 기반 중 최고 관측인 {NAMES[best_paper['method']]}와 영상별 실제 후보 개수를 똑같이 맞췄다. HSV는 기존 점수 순위의 상위 K개이며 균일은 같은 K개를 등간격 배치했다. 정답 개수로 후보 수를 정하지 않았다.",
            '', '| 비교 | 실제 후보 | Precision | Recall | F1 |','|---|---:|---:|---:|---:|']
    for control,label in [('paper',NAMES[best_paper['method']]),('hsv_same_count','전체 HSV · 같은 개수'),('uniform_same_count','균일 · 같은 개수')]:
        subset=[r for r in controls if r['paper_method']==best_paper['method'] and r['budget_per_minute']==6 and r['tolerance_s']==1 and r['control']==control]
        c=metric(sum(r['tp'] for r in subset),sum(r['n_pred'] for r in subset),sum(r['n_ref'] for r in subset))
        lines.append(f"| {label} | {c['n_pred']} | {percent(c['precision'])} | {percent(c['recall'])} | {percent(c['f1'])} |")
        if control=='paper':
            assert c['tp']==best_paper['tp'] and c['n_pred']==best_paper['n_pred']
    lines+=['','## 후보 예산에 따른 precision·recall', '', '| 방법 | 후보/분 상한 | 실제 후보 | Precision | Recall | F1 | FP/분 |', '|---|---:|---:|---:|---:|---:|---:|']
    for method in method_order:
        for budget in cfg['candidate_budgets_per_minute']:
            r=lookup[(method,budget,1)]
            lines.append(f"| {NAMES[method]} | {budget} | {int(r['n_pred'])} | {percent(r['precision'])} | {percent(r['recall'])} | {percent(r['f1'])} | {r['fp_per_minute']:.2f} |")
    contexts=read_csv(out/'hypothetical_context_coverage.csv')
    lines+=['','## 후보 문맥이 영상에서 차지하는 시간','',
            '기본 분당 6개 상한의 후보마다 전후 문맥을 붙였다고 가정하고, 중복 시간 구간을 합친 점유율이다. 실제 LLM 입력 FPS·고유 프레임·토큰·판독 정확도는 측정하지 않았다. 평가 허용 오차와 입력 문맥 길이는 별개다.','',
            '| 방법 | 후보 ±1초 문맥 | 후보 ±3초 문맥 | 후보 ±5초 문맥 |','|---|---:|---:|---:|']
    context_summary=[]
    for method in method_order:
        relevant=[r for r in contexts if r['method']==method and int(r['budget_per_minute'])==6]
        duration=sum(float(r['duration_s']) for r in relevant)
        fractions={f'radius{radius}_time_fraction':sum(float(r[f'context_radius{radius}_covered_s']) for r in relevant)/duration for radius in (1,3,5)}
        context_summary.append(dict(method=method,**fractions))
        lines.append('| '+NAMES[method]+' | '+' | '.join(percent(fractions[f'radius{radius}_time_fraction']) for radius in (1,3,5))+' |')
    table(out/'context_coverage_primary_summary.csv',context_summary)
    lines+=['','## 실행 범위와 한계','',
            f"- DINO 캐시 13편을 검증해 재사용하고 19편·{feature['new_model_image_forwards']:,}프레임을 CPU로 새 추출했다. 새 모델 배치 {feature['new_model_batches']}회, 새 생성형 호출·유료 API 호출은 0회다. 로컬 전력 비용은 미측정이다.",
            '- 기존 차분 5방식은 저장 예측을 재평가했다. 새로 재실행한 것으로 표시하지 않는다. 기존 합산 지표 80행이 일치했다. 특징 추출/검출의 총 시간은 캐시 재사용 여부가 달라 공정한 방법별 속도 순위로 제시하지 않는다.',
            '- 논문 기반 5방식은 같은 DINO 특징을 공유하지만 차분 방식과는 표현도 다르다. 표현과 경계 선택의 효과를 완전히 분리하지 않았다. PELT-L2와 고정 개수 선형 KTS는 같은 구간 비용을 공유하므로 독립적인 증거 다섯 개로 세지 않는다.',
            '- KTS는 고정 예산의 핵심 동적 계획법, Bottom-up은 구간 상수 L2 변형, Foote는 시각 특징으로 옮긴 novelty다. 원 논문의 전체 파이프라인·원래 데이터 점수 재현이 아니다. [정확한 방법·원문·차이](../../README.md)를 따른다.',
            '- 현재 코호트는 기존 개발에 노출됐다. 개인 검수 정답과 팀 합의를 구분한다. 행동 이름 예측, 최종 판독 품질, 로봇 작업 성공, 전체 영상 LLM 대비 절감은 미측정이다.',
            '- `hypothetical_context_coverage.csv`의 ±1/3/5초 문맥 점유율은 시간 창 합집합의 진단이다. 실제 LLM 프레임·토큰 사용량으로 해석하지 않는다.',
            '', '## 검증·원자료', '',
            '- 작은 완전탐색으로 KTS·PELT 두 비용의 목적함수를 확인하고 checkerboard 직접 계산·일대일 매칭·문맥 중복 제거 등 테스트 7개를 통과했다.',
            f"- 독립 ordered-DP가 {independent['conditions_checked']:,}개 영상별 평가의 최대 매칭 수와 최소 오차 합을 모두 확인했다. 특징 32개·라벨 32개 해시와 원래 예측·프로토콜의 불변을 확인했다.",
            f"- 실제 native Gaussian의 clipping·대각선 처리를 반영한 독립 Gram 비용과 가지치기 없는 DP로 KTS·PELT 목적함수 {optimizer['checks']}개를 확인했다. 최대 목적함수 차이는 {optimizer['max_objective_difference']:.3g}다.",
            '- [10개 방법 타임라인](comparison.html) · [합산 CSV](aggregate_scores.csv) · [영상별 CSV](per_video_scores.csv) · [실제 개수 기준선](same_count_controls.csv)',
            '- [예측 시각](predictions.json) · [기본 조건 경계별 포착](boundary_events_primary.csv) · [그룹 단위 paired 차이 구간](paired_group_bootstrap.csv)',
            '- [준비 프로토콜](protocol.json) · [특징 프로토콜](feature_protocol.json) · [검출 프로토콜](detector_protocol.json) · [독립 검증](independent_validation.json)',
            '', '실행 코드·결과는 로컬 작성이다. 이번 요청에서 commit/push를 수행하지 않았다.']
    (out/'report.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    # Bundle the user's default font and its distribution license when available.
    archive=Path.home()/'Downloads/Pretendard-1.3.9.zip'
    if archive.exists():
        with zipfile.ZipFile(archive) as z:
            (out/'PretendardVariable.woff2').write_bytes(z.read('web/variable/woff2/PretendardVariable.woff2'))
            license_name=next((n for n in z.namelist() if n.rsplit('/',1)[-1].lower() in ('license','license.txt','ofl.txt')),None)
            if license_name:
                (out/'FONT-LICENSE.txt').write_bytes(z.read(license_name))
    compact_inputs=[dict(id=i['id'],dish=i['dish'],duration=i['duration_s'],refs=[b['time_s'] for b in i['boundaries']],
                         ref_labels=[b['raw_label'] for b in i['boundaries']]) for i in frozen['inputs']]
    data=dict(inputs=compact_inputs,predictions=predictions,aggregates=aggregate,methods=method_order,names=NAMES)
    template=(HERE/'viewer_template.html').read_text(encoding='utf-8')
    payload=json.dumps(data,ensure_ascii=False,separators=(',',':')).replace('<','\\u003c')
    (out/'comparison.html').write_text(template.replace('__BENCHMARK_DATA__',payload),encoding='utf-8')
    source_files=[p for p in HERE.iterdir() if p.is_file() and p.suffix in ('.py','.json','.md','.html')]
    with zipfile.ZipFile(out/'source_snapshot.zip','w',zipfile.ZIP_DEFLATED) as z:
        for source in source_files:
            z.write(source,source.name)
    dump(out/'source_snapshot_sha256.json',{p.name:sha(p) for p in source_files})
    dump(out/'run_status.json',dict(status='results_validated_pending_viewer_qa',results_validated_utc=datetime.now(timezone.utc).isoformat(),
                                    videos=32,methods=10,conditions=5120,
                                    feature_extraction='completed',detector_execution='completed',
                                    independent_matching='passed',independent_optimization='passed',
                                    viewer_validation='pending',
                                    paid_api_calls=0,generative_calls=0,remote_publication='not performed'))
    dump(out/'report_validation.json',dict(status='passed',videos=32,methods=10,source_groups=len(groups),
                                           same_count_control_rows=len(controls),font_bundled=(out/'PretendardVariable.woff2').exists(),
                                           report_sha256=sha(out/'report.md'),html_sha256=sha(out/'comparison.html'),
                                           source_snapshot_sha256=sha(out/'source_snapshot.zip'),
                                           reporting_source_sha256=sha(Path(__file__))))
    print(json.dumps(dict(status='completed',videos=32,methods=10,best_observed=ranked[0]['method'],f1=ranked[0]['f1'])),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--run-id',required=True);main(p.parse_args().run_id)
