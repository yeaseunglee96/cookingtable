"""Publish measured paired-reference diagnostics using the shared report renderer."""
from collections import defaultdict
import benchmark20 as b

NAMES={'baseline':'차분 TCN','mobile':'Mobile 확인기','fixed_rescue':'고정 구제',
       'extended_union':'지원 확장 union','native_common_parent':'18D 공통 부모'}
def pct(v):return '—' if v is None else f'{100*v:.2f}%'
def main():
    data=b.read(b.OUT/'results.json');b.read(b.OUT/'verification.json')
    def get(method,target='context_observed',cohort='primary17',support=None):
        return next(x for x in data['aggregate'] if x['method']==method and x['reference']==target and x['cohort']==cohort and (support is None or x['support']==support))
    old=get('extended_union','old');new=get('extended_union')
    cap=round(new['reference_count']*new['count_capacity_recall_ceiling'])
    report=f'''# 새 문맥 라벨로 평가하면 S1 경계 성능은 어떻게 달라지는가?

| 항목 | 내용 |
|---|---|
| 작성 · 상태 | Codex · 2026-10-27 · 고정 예측 재평가 완료, 사람 의미 검수·재학습 전 |
| Jira | S15P31E109-193 · Story31 · Epic1 · Draft MR144 |
| 질문 | 기존 S1 예측이 새 동작 회차 경계를 얼마나 덮으며, 출력 부담과 누락은 어디에서 생기는가? |
| 대상 | pilot20 TRAIN 원본20개·보존35클립. 주집계는 입력 범위 준수17원본, 전체20개는 격리 포함 민감도 |
| 정답 성격 | 기존·새 참조 모두 미검수 AI. AI100 예외 정책 적용, 사람 reviewed 상태 변경 없음 |
| 평가 층 | 동일한 S1 저장 예측에 기존/새 참조만 교체. 의미 정확도·재학습 효과·S3/S4 평가 아님 |
| 판독 주체 | 사용자 AGY4콘솔의 미검수 관찰. actual provider 모델 미확인, 이번 지표 계산은 로컬 Python |
| 기준선 · 상한 | 차분 TCN·Mobile·고정 구제, 별도 지원 범위의18D 부모/확장 union. 출력 수에 따른 위치 무관 recall 상한 별도 |
| 개발 · 평가 분할 | 모두 기존 TRAIN·개발 노출 자료, 새 독립 test/validation 없음 |
| 매칭 · 허용 오차 | 최대 수1:1 점 매칭 ±3초 주지표, ±1/5초 민감도. 새 경계의 관측 구간 매칭도 별도 |
| 모델 · 비용 | 기존 prediction JSON 재사용. 새 추론0·학습0·임계값 fit0. API비용·실제 추론시간·B2C 지연 미측정 |
| 예산 | 저장된35클립,48집계군·840클립행·3360독립 매칭 검증. 지표 계산 {data['metric_wall_s']:.3f}초는 추론 시간이 아님 |
| 코드 · 자료 | benchmark20.py, runs/benchmark20-v1/protocol.json·results.json·verification.json |

![고정 예측과 두 참조의 비교](figures/benchmark20.svg)

**그림 1.** 예측·모델·임계값을 바꾸지 않고 참조 정의만 바꿉니다. S3·S4 병합과 새 라벨 학습은 수행하지 않았습니다.

## 요약

**쉽게 말하면** 같은 예측도 참조가 세밀해지면 점수가 크게 바뀝니다. 입력 범위 준수17원본에서 기존 경계{old['reference_count']}개가 새 관찰 경계{new['reference_count']}개가 됐습니다. 지원 확장 union의 출력은{new['prediction_count']}개로 그대로이며, ±3초 precision은{pct(old['metrics']['3']['precision'])}→{pct(new['metrics']['3']['precision'])}, recall은{pct(old['metrics']['3']['recall'])}→{pct(new['metrics']['3']['recall'])}, F1은{pct(old['metrics']['3']['f1'])}→{pct(new['metrics']['3']['f1'])}입니다. 모델이 좋아지거나 나빠진 결과가 아니라 평가 대상이 달라진 결과입니다.

새 참조에서는 예측 수만으로 계산한 recall 최대치가{pct(new['count_capacity_recall_ceiling'])}입니다. 실제{pct(new['metrics']['3']['recall'])}와 가깝습니다. 세밀한 회차 전부를 찾는 목표라면 기존 출력 예산·지원 범위를 먼저 점검해야 합니다. 동시에 새 라벨에는 의미 오류 사례도 있으므로 높은 precision을 실제 영상 정확도로 승격하지 않습니다.

## 1. 질문과 범위

원본 라벨 수집 뒤 실제 수치 평가를 추가했습니다. 기존200실험의 차분TCN·Mobile·고정 구제 예측, 기존18D 부모와 native 지원 확장 union을 재사용합니다. 새 모델을 실행하거나 가중치·임계값·NMS를 조정하지 않았습니다. 기존 실험의 임계값 선택·TRAIN 노출은 그대로이며, 이번17원본 결과로 운영 후보를 고르지 않습니다.

## 2. 정답 자료

주집계는 한 클립이라도 입력 범위를 이탈한 원본 전체를 제외한17원본입니다. old/new에 같은 원본과 같은 보존 구간을 씁니다. 전체20원본은 이탈 포함 민감도에만 둡니다. 입력 범위 준수가 의미 정확도나 사람 검수 완료를 뜻하지 않습니다. 서로 다른 사람 저자나 새 정답 합의를 만들지 않습니다.

기존 참조는 원래 project와 boundary-supervision의 unknown 닫힌 구간·clip 끝 제외를 그대로 재현했습니다. 새 주참조는 두 표본 모두 observed이며 회차·동작·외형·출발지·도착지 중 변화가 있는 인접 관찰입니다. 양쪽이 idle인 메타데이터 변화는 제외합니다. uncertain 전환까지 포함한 전체 후보는 별도 민감도입니다. 같은 기존 annotation coverage/unknown/edge 필터를 적용하며, 모델의 넓은 문맥 마스크로 새 FN 분모를 줄이지 않습니다.

새 짧은 경계는 양쪽 이웃이 관측된 내부 active span 중3표본초 이하인 구간의 양끝입니다. 기존 짧은 경계는 기존3초 이하 segment의 양끝입니다. 서로 같은 목표의 개선율로 비교할 수 없으며,1fps 사이에 보이지 않은 실제 짧은 동작은 평가할 수 없습니다. review-todo와 기존 reviewed 플래그는 변경하지 않았습니다.

## 3. 방법과 비교 대상

strict는 기존 공통 지원 i-11부터i+8의 고정 예측입니다. historical point sensitivity는 해당 과거 마스크에서 실제 저장된 별도 예측으로, strict의 단순 필터 제거 효과라고 단정하지 않습니다. 지원 확장 union은 native i-4부터i+3 등 자체 조건을 가진 별도 방법이며, 공통 마스크 모델과 같은 지원 범위의 분류기 우열 비교가 아닙니다. 18D 부모의 예측도 그때 저장된 값을 유지합니다.

계산 전에 protocol과 코드·선택·35클립의 참조/관찰/프레임·기존 예측 해시를 고정했습니다. 관찰 결과는 이미 읽었으므로 블라인드 사전등록 실험은 아닙니다. 계산 후 새 경계에 맞춰 동의어 병합·수동 삭제·라벨 보정·출력 수 조정은 하지 않았습니다.

## 4. 측정 방법

클립 안에서만 원래1:1 최대매칭을 수행합니다. 예측 시간 좌표에 맞춘 nominal1fps의 오른쪽 관측 시점을 새 경계 대표값으로 쓰고 실제 decoded PTS와 왼쪽~오른쪽 관측 구간은 reference_audit에 보존합니다. ±3초가 주지표, ±1/5초가 민감도이며 실제 onset 오차3초 이내를 증명하는 것은 아닙니다. 추가 구간 매칭은 이 관측 구간을±3초 확장한 별도 민감도입니다.

독립 augmenting-path 이분매칭으로 모든 점/구간 매칭의 최대 개수를 확인했습니다. 기존 참조에 대해서는 원래 결과의35클립×2마스크×3모델×3허용오차=630개 지표를 재현했습니다. 원본별로 합친 micro counts를 쓰며 빈 분모는 문서에서—로 표시합니다. 지표 계산 속도를 추론·API·제품 지연으로 사용하지 않습니다.

## 5. 결과

주집계17원본·보존{new['clips']}클립·{new['duration_s']:.3f}초, ±3초입니다. 아래에서 각 행의 old→new는 같은 예측에 대한 참조 교체이고, 행 사이의 지원 범위는 서로 다릅니다.

| 지원 · 방법 | 참조 | 경계 수 | 출력 수 | Precision | Recall | F1 | 반복 수 · 범위 |
|---|---|---:|---:|---:|---:|---:|---|
'''
    for support,method in [('strict','baseline'),('strict','mobile'),('strict','fixed_rescue'),('strict_common_parent18D','native_common_parent'),('native_expansion','extended_union')]:
        for target,label in [('old','기존 AI'),('context_observed','새 관찰 AI')]:
            x=get(method,target,support=support);m=x['metrics']['3']
            report+=f"| {support} · {NAMES[method]} | {label} | {x['reference_count']} | {x['prediction_count']} | {pct(m['precision'])} | {pct(m['recall'])} | {pct(m['f1'])} | 고정1회·17원본 |\n"
    report+='\n과거 point 마스크의 저장 예측 민감도입니다. 공통 마스크 결과와 합산하지 않습니다.\n\n| 방법 | 참조 | 출력 수 | Precision | Recall | F1 |\n|---|---|---:|---:|---:|---:|\n'
    for method in ('baseline','mobile','fixed_rescue'):
        for target,label in [('old','기존 AI'),('context_observed','새 관찰 AI')]:
            x=get(method,target,support='historical_point_sensitivity');m=x['metrics']['3']
            report+=f"| {NAMES[method]} | {label} | {x['prediction_count']} | {pct(m['precision'])} | {pct(m['recall'])} | {pct(m['f1'])} |\n"
    report+='\n지원 확장 union의 허용오차 민감도입니다.\n\n| 허용오차 | 기존 P / R / F1 | 새 P / R / F1 |\n|---|---|---|\n'
    for t in ('1','3','5'):
        cells=[' / '.join(pct(x['metrics'][t][k]) for k in ('precision','recall','f1')) for x in (old,new)]
        report+=f"| ±{t}초 | {cells[0]} | {cells[1]} |\n"
    report+=f'''
새 경계의 관측 구간을 허용하는 매칭에서 union recall은{pct(new['interval_sensitivity_recall_at3'])}입니다. 오른쪽 대표 시각만 써서{pct(new['metrics']['3']['recall'])}가 된 영향은 이 민감도에서는 작습니다. 새 참조의 내부 짧은 관찰 경계는{new['metrics']['3']['short_reference_count']}개이며, 주매칭에서{new['metrics']['3']['short_missed']}개 미매칭({pct(new['metrics']['3']['short_omission_rate'])})입니다. 이것은 독립 확인된 실제 동작 누락률이 아닙니다.

## 6. 무엇을 놓쳤나(사례)

새 참조423개 중 union 미매칭은326개입니다. 클립별 출력 수만으로 가능한 매칭은 최대{cap}개이므로, 위치를 모두 이상적으로 맞춰도 최소{new['reference_count']-cap}개는 남습니다. 실제 매칭97개와 이 상한의 차이는{cap-new['metrics']['3']['tp']}개입니다. 여기서 출력 부족은 여러 짧은 phase를 S1 타깃으로 삼는 정의 아래의 결과이며, 그 모든 phase가 서비스에 필요한 독립 경계라는 뜻은 아닙니다. 현 단계에서 일찍 병합하지 않고 S3·S4가 필요 여부를 판단한다는 원칙과 함께 검토해야 합니다.

라벨 자체의 반례도 남습니다. 2f7034bb 표본10·11은 실제 손/젓가락 취급을 idle로 놓쳤고,4faa3228 표본81~83은 현재 화면의 세척 근거 없이 rinsing을 지속했습니다. 따라서423개 참조에 없는 실제 동작은 FN으로 세지 못하고, 잘못 추가된 경계 근처의 예측은 TP가 될 수 있습니다. 정확한 OID·PTS·이미지·에이전트 대조는 pilot20 보고서와 agent-window-findings.json에 보존했습니다.

## 7. 다음 단계에 주는 것(제안)

기존 거친 참조에서 FP였던 예측이 새 세부 참조와 매칭될 여지가 큽니다. 따라서 낮은 기존 precision 전부를 불필요한 호출로 단정하면 안 됩니다. 반대로 새 참조는 더 조밀하고±3초 매칭을 쓰므로 높은 precision이 실제 의미 정확도를 보장하지 않습니다. 현재 결과는 참조 정책에 민감하다는 근거입니다.

이17원본에서 세밀한 회차 보존을 목표로 하면, 기존 출력 수만으로 높은 recall을 얻을 수 없습니다. 후속은 고정된 라벨 정책 아래 후보 예산·근접 경계 억제·지원 범위를 검토하고, S3·S4의 제거 후 남는 경계·실제 호출 수·처리 지연을 측정하는 순서가 적절합니다. 이 벤치에서는 그 후속 변경이나 새 라벨 학습을 실행하지 않았습니다.

## 8. 한계와 비용

지원 확장 union의 출력은 old/new 모두{new['prediction_count']}개, 보존 영상 분당{new['predictions_per_retained_minute']:.3f}개로 동일합니다. 미매칭 출력은48→10개, 분당{old['metrics']['3']['unmatched_predictions_per_retained_minute']:.3f}→{new['metrics']['3']['unmatched_predictions_per_retained_minute']:.3f}개로 바뀌지만 실제 호출·컴퓨팅 비용이 줄어든 것은 아닙니다. 같은 출력에 대한 해석만 바뀌었습니다. API 청구·S3/S4 실행·B2C 지연은 미측정입니다.

전체20원본은 범위 이탈3원본이 포함된 민감도입니다. 주결과를 대체하지 않습니다.

| 집계 | 참조 | 경계 수 | 출력 수 | Precision | Recall | F1 |
|---|---|---:|---:|---:|---:|---:|
'''
    for cohort in ('primary17','all20_quarantine_sensitivity'):
        for target in ('old','context_observed','context_all_sensitivity'):
            x=get('extended_union',target,cohort);m=x['metrics']['3']
            report+=f"| {cohort} | {target} | {x['reference_count']} | {x['prediction_count']} | {pct(m['precision'])} | {pct(m['recall'])} | {pct(m['f1'])} |\n"
    report+='''
입력 범위 준수는 의미 검수와 다릅니다. TRAIN 노출·제한된 길이층·20원본 보존 길이의 전체AI100 대비2.48%·1fps 미관측·서로 다른 reference granularity를 보존합니다. 새 라벨을 학습하면 모델이 개선된다는 인과 결론이나 운영 승격 근거는 아닙니다.

## 9. 재현

benchmark20.py freeze로 코드/입력을 고정한 뒤 run, verify_benchmark20.py, report_benchmark20.py 순서입니다. 기존 protocol을 덮어쓰지 않습니다. runs/benchmark20-v1/results.json은 모든 클립의 예측·참조·매칭·누락을, reference_audit/는 필터 제외·실제PTS·관측 구간을 포함합니다. 원래 AI100 예측과 원래 라벨·project·reviewed 상태는 읽기만 했습니다. 코드 읽기는 http://127.0.0.1:18766/read/S15P31E109-193 이며, 보고서는 공용P/Pretendard로 생성합니다.

## 10. 정정 이력

2026-10-27 사용자 요청으로 라벨 회수에 이어 실제 벤치를 추가했습니다. 기존 pilot20 관찰·규칙·실패 영수증·이전 보고서는 그대로 보존합니다. 새 결과를 사람 정답이나 전체100 학습 성능으로 바꾸지 않습니다. Task193은 계속 진행 중이며 전체 확대·재학습·의미 검수·S3/S4 서비스 비용 검증은 남아 있습니다.
'''
    (b.HERE/'report/benchmark20.md').write_bytes(report.encode('utf8'))
    steps=[('고정 S1 예측','추론·학습·fit 없음'),('기존 / 새 AI 참조','같은 영상·다른 해상도'),('17원본 주집계','20원본 격리 민감도'),('1:1 경계 벤치','P·R·누락·출력/분')]
    svg=['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1120 160" role="img" aria-labelledby="bench20-title bench20-desc"><title id="bench20-title">고정 예측에 두 참조를 적용하는 벤치</title><desc id="bench20-desc">모델과 출력을 고정하고 기존 라벨과 문맥 라벨의 경계 매칭을 비교한다.</desc><defs><marker id="bench20-arrow" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto"><path d="M0 0L8 4L0 8" fill="#8050b9"/></marker></defs>']
    for i,(title,desc) in enumerate(steps):
        x=12+i*280
        svg.append(f'<g data-step="{i+1}" data-label="{title}"><rect x="{x}" y="20" width="250" height="100" rx="10" fill="white" stroke="#8050b9"/><text x="{x+125}" y="61" text-anchor="middle" font-family="Pretendard,sans-serif" font-size="20">{title}</text><text x="{x+125}" y="91" text-anchor="middle" font-family="Pretendard,sans-serif" font-size="15">{desc}</text>')
        if i<3:svg.append(f'<path class="flow-line" d="M{x+250} 70H{x+278}" stroke="#8050b9" fill="none" marker-end="url(#bench20-arrow)"/>')
        svg.append('</g>')
    svg.append('</svg>')
    (b.HERE/'report/figures/benchmark20.svg').write_bytes(''.join(svg).encode('utf8'))
    print('WROTE report/benchmark20.md')

if __name__=='__main__':main()
