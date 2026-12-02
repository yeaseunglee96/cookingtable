"""Measured report for the suppression-only ablation, no operational promotion."""
import benchmark20 as b
import suppression20 as s

def pct(x):return '—' if x is None else f'{x*100:.2f}%'
def main():
    d=b.read(s.OUT/'results.json');b.read(s.OUT/'verification.json')
    def get(gap,family='nms_and_distance',target='context_observed',cohort='primary17'):
        return next(x for x in d['aggregate'] if x['family']==family and x['distance_s']==gap and x['reference']==target and x['cohort']==cohort)
    base=get(3);one=get(1);zero=get(0)
    text=f'''# 후보 억제 간격만 줄이면 짧은 동작 경계가 더 살아나는가?

| 항목 | 내용 |
|---|---|
| 작성 · 상태 | Codex · 2026-10-27 · 후보 억제 완화 실험 완료, 운영 설정 변경 없음 |
| Jira | S15P31E109-193 · Story31 · Epic1 · Draft MR144 |
| 질문 | 같은 점수·임계값에서3초 후보 억제만 줄이면 recall과 후보 부담이 어떻게 바뀌는가? |
| 대상 | 기존 pilot20의35보존클립. 입력 범위 준수17원본이 주집계,20원본은 이탈 포함 민감도 |
| 정답 성격 | 기존·새 라벨 모두 미검수 AI, AI100 예외 정책. 사람 reviewed 플래그 변경 없음 |
| 평가 층 | native_expansion의18D 추가후보 선택. 기존 Mobile 후보·점수·마스크·1fps 고정 |
| 판독 주체 | 기존 AGY4콘솔 관찰을 참조로 사용, 실제 provider 모델 미확인. 이번은 NumPy 저장 점수 계산 |
| 기준선 · 상한 | 원래3초 설정107출력,3초 재현 gate.2/1/0초의 두 억제 실험군, 운영 채택 없음 |
| 개발 · 평가 분할 | 노출된 TRAIN17원본, 새 holdout/validation 선택 없음 |
| 매칭 · 허용 오차 | 고정 참조·최대1:1 매칭 ±3초 주지표, ±1/5초 민감도.1fps 대표시각 |
| 모델 · 비용 | 공통18D L2=.01·확장18D L2=.001 점수와 threshold=.65 고정. 새 추론/학습/fit/API0 |
| 예산 | 두 실험군×4간격,35클립의 기존 점수만 사용. 추가 프레임·임베딩 없음. 분당 후보는 호출 부담 대리지표 |
| 코드 · 자료 | suppression20.py, runs/suppression20-v1/protocol.json·score_inputs.npz·results.json·verification.json |

![후보 억제만 바꾼 실험 흐름](figures/suppression20.svg)

**그림 1.** 원래3초 출력을 재현한 뒤 같은 점수의 근접 후보 선택만 바꿉니다. 새 프레임·새 학습·S3/S4 실행은 없습니다.

## 요약

**쉽게 말하면** 억제를 줄이면 새 라벨과 맞는 경계를 더 찾았습니다. 주집계17원본에서3→1초로 완화하면 후보107→144개, precision90.65→90.28%, recall22.93→30.73%, F136.60→45.86%입니다. 추가37후보에 대해 TP33·FP4가 늘었고 이 조건에서는 기존107후보가 모두 유지됐습니다. 실제 의미 정확도나 서비스 비용을 검증한 것은 아닙니다.

0초에서는156후보·P87.18%·R32.15%·F146.98%입니다.1초보다12후보를 더 내서 TP6·FP6이 늘었습니다. recall을 더 올릴지 후보 부담을 억제할지에 따라 선택이 달라집니다.1초는 후속 평가 조건으로 유망하나 이번 노출된 TRAIN 수치로 운영 기본값을 바꾸지 않습니다.

## 1. 질문과 범위

사용자가 요청한 후보 억제 완화만 시험했습니다. 여기서 바꾼 것은18D 점수의 local peak NMS와 union의 근접 제외 간격입니다. 고정 Mobile 기본 후보 자체의 NMS3은 재계산하지 않았습니다. 따라서 전체 S1 경로의 모든 억제를 푼 실험은 아닙니다. 기존 알고리즘 소스·설정과 이전 벤치는 보존하고 실험 결과만 추가합니다.

## 2. 정답 자료

주집계는 입력 범위 이탈이 없는17원본·{base['clips']}클립·{base['duration_s']:.3f}초입니다. 같은 새 observed 관찰 경계423개와 기존AI 경계120개를 각 설정에 적용합니다. 범위 이탈이 있는3원본은 원본 전체를 제외하며,20원본은 별도 민감도입니다. 입력 범위 준수는 의미 검수 완료를 뜻하지 않습니다.

새 참조 변환·unknown 닫힌 구간·annotation coverage·clip 끝 제외·짧은 내부 관찰 회차 정의는 직전 benchmark20 protocol을 그대로 씁니다. 새 라벨의 손 취급 누락·근거 없는 rinsing 지속 사례도 남아 있습니다. 현재 결과로 라벨을 정답 수정하거나 reviewed를 체크하지 않았습니다.

## 3. 방법과 비교 대상

원래 Mobile 후보를 그대로 두고 common18D의 score≥.65 local peak를 추가한 뒤, native18D에서 공통 지원 밖에 있는 후보를 추가합니다. 공통 점수는L2=.01, 확장 점수는L2=.001로 원래 선택된 파일을 해시 확인해 재사용했습니다. 공통 i-11부터i+8, native i-4부터i+3 마스크·1fps·유효 표본·라벨은 같습니다.

distance_only 실험군은 peak NMS3을 그대로 두고 Mobile↔공통추가 및 부모↔확장추가 간 근접 제외 거리만3/2/1/0초로 줄입니다. nms_and_distance 실험군은 그 두 제외 거리와18D peak NMS를 함께 같은 간격으로 줄입니다. 원래 Mobile 후보는 두 실험군에서 모두 고정입니다.

0초에서도 score≥.65·local maximum·지원 마스크·unknown 필터는 유지합니다. 모든 표본을 후보로 내는 방식이 아닙니다. 두 실험군의3초 조건 모두35클립 전체에서 원래 부모/최종 후보를 정확히 재현한 뒤 완화 조건을 평가했습니다. 기존 GPU 가중치·인코더를 다시 실행하지 않았고, 원래 바이너리가 있는 기본worktree 캐시를 읽어 선택35클립 점수/시간/마스크만 별도 NPZ로 보존했습니다.

## 4. 측정 방법

계산 전에 코드·선택 점수·마스크·이전 벤치 입력/참조의 SHA와 유한 비교 조건을 고정했습니다. 기존 경계 관찰과 이전 벤치를 이미 봤으므로 독립 블라인드 실험은 아닙니다. ±1/3/5초 최대1:1 매칭을 독립 augmenting-path 계산으로2520회 검산했습니다.3초 기준의 기존 지표630개와35클립 예측을 재현했고,840클립행의 임계값·지원범위·후보 출처와48집계군을 확인했습니다.

score-ranked greedy NMS는 간격을 줄이면 기존 후보가 다른 후보로 교체될 수 있습니다. 후보 수뿐 아니라3초 대비 추가/소실 시각을 보존했습니다. 강제로 기존 후보를 합쳐 넣어 단조 증가하도록 알고리즘을 바꾸지 않았습니다. 분당 출력은 보존 길이를 분모로 하며 실제 API호출·청구·S3/S4 지연은 미측정입니다.

## 5. 결과

새 관찰AI 참조423개,17원본,±3초입니다. 먼저18D NMS와 합집합 제외 거리를 함께 바꾼 결과입니다.

| 억제 간격 | 후보 수 | Precision | Recall | F1 | 반복 수 · 범위 |
|---|---:|---:|---:|---:|---|
'''
    for gap in (3,2,1,0):
        x=get(gap);m=x['metrics']['3']
        text+=f"| {gap}초 | {x['prediction_count']} | {pct(m['precision'])} | {pct(m['recall'])} | {pct(m['f1'])} | 고정1회·17원본 |\n"
    text+='\n출력 부담과 짧은 관찰 경계 미매칭입니다. 짧은 관찰 경계는 같은402개이며 실제 물리적 동작 누락률이 아닙니다.\n\n| 간격 | TP / FP / FN | 후보/분 | 짧은 경계 미매칭 | 추가 / 소실 후보 |\n|---|---|---:|---:|---|\n'
    for gap in (3,2,1,0):
        x=get(gap);m=x['metrics']['3']
        text+=f"| {gap}초 | {m['tp']} / {m['fp']} / {m['fn']} | {x['outputs_per_retained_minute']:.3f} | {m['short_missed']}/402 | {x['added_vs3']} / {x['removed_vs3']} |\n"
    text+='\npeak NMS3을 유지하고 union 근접 제외만 줄인 별도 실험군입니다.\n\n| 제외 간격 | 후보 수 | Precision | Recall | F1 |\n|---|---:|---:|---:|---:|\n'
    for gap in (3,2,1,0):
        x=get(gap,'distance_only');m=x['metrics']['3']
        text+=f"| {gap}초 | {x['prediction_count']} | {pct(m['precision'])} | {pct(m['recall'])} | {pct(m['f1'])} |\n"
    text+='\n허용오차 민감도: NMS와 제외 거리를 함께 바꾼 새 참조 결과입니다.\n\n| 간격 | ±1초 P / R | ±3초 P / R | ±5초 P / R |\n|---|---|---|---|\n'
    for gap in (3,2,1,0):
        x=get(gap);cells=[' / '.join(pct(x['metrics'][tol][k]) for k in ('precision','recall')) for tol in ('1','3','5')]
        text+=f"| {gap}초 | {' | '.join(cells)} |\n"
    text+='''
## 6. 무엇을 놓쳤나(사례)

1초 설정에서도423개 참조 중293개가 미매칭이며, 짧은 관찰 경계402개 중280개가 미매칭입니다.0초에서도 recall은32.15%에 머뭅니다. 근접 억제만이 유일한 제약은 아닙니다. local peak·score threshold·지원 마스크·고정 Mobile 후보·1fps 정보량을 그대로 두었기 때문에 이 결과만으로 남은 원인별 기여를 구분할 수 없습니다. 이번 실행에서는 그 조건을 더 바꾸지 않았습니다.

2초에서는3초 후보 하나가 사라지고29개가 추가됐습니다. 작은 NMS 간격이 모든 원래 후보를 항상 보존한다는 보장은 없다는 실제 사례이며 정확한 clip·시각은 per_clip candidate_provenance에 있습니다.1초 설정에서는 기존107후보가 모두 남았습니다. 후보를 추가했다는 사실과 실제 짧은 동작을 맞혔다는 판단은 구분합니다.

## 7. 다음 단계에 주는 것(제안)

1초는 후속 S3/S4 검증 조건으로 검토할 만합니다. 같은 score threshold에서 후보34.58% 증가로 새 참조 recall7.80%p를 회복하고 precision 감소는0.37%p였습니다. 완전 해제는1초보다 후보12개를 더 내고 TP6·FP6을 추가해, 그 추가분의 부담이 커집니다. 이 비용 선호를 숨기고 F1이 가장 높은0초를 자동 채택하지 않습니다.

후속은 같은 라벨 정책과 후보 목록으로 S3/S4 제거 후 최종 경계 보존·호출 수·처리 시간을 확인하는 것이 적절합니다. 전체100 확대·새 라벨 학습·프레임 추가·임계값 완화·운영 설정 변경은 이번 요청 범위에서 수행하지 않았습니다.

## 8. 한계와 비용

기존 거친 참조로 평가하면 같은 추가 후보의 해석이 달라집니다. 아래는 NMS와 제외 거리를 함께 바꾼17원본 결과입니다.

| 간격 | 기존AI P / R / F1 | 새 관찰AI P / R / F1 |
|---|---|---|
'''
    for gap in (3,2,1,0):
        cells=[' / '.join(pct(get(gap,target=target)['metrics']['3'][k]) for k in ('precision','recall','f1')) for target in ('old','context_observed')]
        text+=f"| {gap}초 | {' | '.join(cells)} |\n"
    text+='\n범위 이탈3원본이 포함된 전체20원본은 별도 민감도이며 주결과를 대체하지 않습니다.\n\n| 간격 | 후보 수 | Precision | Recall | F1 |\n|---|---:|---:|---:|---:|\n'
    for gap in (3,2,1,0):
        x=get(gap,cohort='all20_quarantine_sensitivity');m=x['metrics']['3']
        text+=f"| {gap}초 | {x['prediction_count']} | {pct(m['precision'])} | {pct(m['recall'])} | {pct(m['f1'])} |\n"
    text+=f'''
조밀한 미검수AI 참조와±3초 매칭이므로 P90%를 의미 정확도 확보로 해석하지 않습니다. TRAIN 노출·17원본의 제한된 길이층·전체20보존 길이의AI100 대비2.48%·1fps 미관측 한계도 유지됩니다. 실제 추론·API비용·B2C 대기시간은 측정하지 않았습니다. 지표 및 저장 점수 후처리{d['score_processing_wall_s']:.3f}초는 전체 영상 처리 시간이 아닙니다. 같은 입력을 CPU로 계산했으며 GPU/AGY/외부API 호출은 없습니다.

## 9. 재현

suppression20.py prepare, suppression20.py run, verify_suppression20.py, report_suppression20.py 순서입니다. 고정 protocol은 덮어쓰지 않습니다. input_receipts에 원래 NPZ 경로·SHA·읽은 바이너리 위치를, score_inputs.npz에 선택35클립의 동일한 점수/시간/마스크를 남겨 다른PC에서도 원래 캐시 전체를 읽지 않고 재현할 수 있습니다. results.json에는 모든 시각·매칭·누락·추가/소실 후보가 있습니다. 원래 캐시·라벨·project·reviewed 플래그는 수정하지 않았습니다.

[코드 따라 읽기](http://127.0.0.1:18766/read/S15P31E109-193), [기존 참조 교체 벤치](benchmark20.md), [라벨 회수·반례 보고서](pilot20.md). 문서는 공용P/Pretendard로 생성했습니다.

## 10. 정정 이력

2026-10-27 사용자 요청으로 근접 후보 억제만 완화한 실험을 추가했습니다. 이전 라벨링과 벤치 protocol·소스·결과·실패 영수증을 보존했습니다. 새 학습·의미 검수·운영 승격 없이 연구 결과만 공유하며 Task193은 계속 진행 중입니다.
'''
    (b.HERE/'report/suppression20.md').write_bytes(text.encode('utf8'))
    svg=(b.HERE/'report/figures/benchmark20.svg').read_text('utf8')
    for a,z in [('bench20','supp20'),('고정 예측에 두 참조를 적용하는 벤치','같은 점수의 후보 억제만 줄이는 실험'),
      ('모델과 출력을 고정하고 기존 라벨과 문맥 라벨의 경계 매칭을 비교한다.','점수와 임계값을 고정하고3초 후보를 재현한 뒤2초1초0초로 억제를 줄여 비교한다.'),
      ('고정 S1 예측','고정18D 점수'),('추론·학습·fit 없음','임계값·지원 고정'),
      ('기존 / 새 AI 참조','3초 후보 재현'),('같은 영상·다른 해상도','원래107개 일치'),
      ('17원본 주집계','2·1·0초 억제'),('20원본 격리 민감도','다른 조건은 동일'),
      ('1:1 경계 벤치','17원본 경계 벤치')]:svg=svg.replace(a,z)
    (b.HERE/'report/figures/suppression20.svg').write_bytes(svg.encode('utf8'))
    print('WROTE report/suppression20.md')

if __name__=='__main__':main()
