"""Regenerate the living synthesis from immutable round receipts."""
import hashlib
import json
from pathlib import Path
import subprocess

H = Path(__file__).resolve().parent
R = H.parents[2]
M = H.with_name('20261026_S15P31E109-193_mobile_context')
C = H.with_name('20261026_S15P31E109-193_context_confirm')


def read(p):
    return json.loads(p.read_text('utf-8'))


def main():
    stopped=H.with_name('20261026_S15P31E109-193_human_dev').joinpath('research_stop.json').exists()
    specs = [(C, 'contrast_v1', 'Gemma 대조 요약'),
             (M, 'mobile_v1', 'MobileNet 대조 요약'),
             (M, 'robust_hybrid_v1', '영상 내부 정규화·혼합'),
             (M, 'robust_only_v1', '영상 내부 정규화'),
             (M, 'union_native_v1', '움직임+의미 후보 합집합'),
             (M, 'union_samecap_v1', '동일 후보 수 합집합'),
             (H, 'internvideo_v1', 'InternVideo 대조 요약'),
             (H, 'pair_mobile_v1', 'MobileNet 전체 벡터 관계 학습'),
             (H, 'pair_video_v1', 'InternVideo 전체 벡터 관계 학습'),
             (H, 'pair_gemma_v1', 'Gemma 전체 벡터 관계 학습'),
             (H, 'global_segments_v2', '전역 구간화·초기 벌점'),
             (H, 'global_segments_fine_v1', '전역 구간화·낮은 벌점'),
             (M, 'obal_v2', '원본 먼저 균등 추출')]
    for run, label in [('soft075_v1', 'Gaussian σ0.75초'), ('soft150_v1', 'Gaussian σ1.5초'), ('soft250_v1', 'Gaussian σ2.5초')]:
        specs.append((M, run, label))
    table = '| 방법 | 탐색 P/R/F1 (%) | 개발 P/R/F1 (%) | FP/분 | 짧은 경계 누락 (%) | 반복 수 · 범위 |\n|---|---:|---:|---:|---:|---|\n'
    rows = []
    evidence = []
    registry = []
    for root, run, label in specs:
        d = root / 'runs' / run
        if not (d / 'round_completion.json').exists():
            table += f'| {label} | 진행 또는 준비 중 | 미판정 | 미판정 | 미판정 | 완료 수치 없음 |\n'
            continue
        records = read(d / 'results.json')['rows']
        best_id = read(d / 'selection_freeze.json')['best']
        best = next(x for x in records if x['id'] == best_id)
        dev = read(d / 'exposed_development.json')['candidate']
        tune = best['selection']['micro']['3']
        metrics = dev['micro']['3']
        values = lambda x: '/'.join(f'{100*x[k]:.2f}' for k in ['precision', 'recall', 'f1'])
        table += f"| {label} | {values(tune)} | {values(metrics)} | {dev['fp_per_eligible_minute']:.3f} | {100*dev['short_omission_rate']:.2f} | seed104 1회·{len(records)}조건 |\n"
        rows.append({'run': run, 'selected_trial': best_id, 'tune': tune, 'exposed_development': metrics,
                     'fp_per_eligible_minute': dev['fp_per_eligible_minute'], 'short_omission_rate': dev['short_omission_rate'],
                     'promotion': 'hold', 'scope': 'AI-only previously exposed development, not final test'})
        protocol = read(d / 'protocol.json')
        registry.append({'run':run,'method':label,'hypothesis':protocol.get('hypothesis',protocol.get('config',{}).get('hypotheses')),
                         'condition_count':len(records),'fitted_verifier_count':len({x['model_dir'] for x in records if 'model_dir' in x}),
                         'decision':'hold','reason':'No joint precision/recall improvement established; exposed development only',
                         'protocol_path':(d/'protocol.json').relative_to(R).as_posix()})
        for name in ['protocol.json', 'selection_freeze.json', 'exposed_development.json', 'round_completion.json']:
            f = d / name
            evidence.append({'path': f.relative_to(R).as_posix(), 'sha256': hashlib.sha256(f.read_bytes()).hexdigest()})
    # Sigma is selected on tune8 only, never on the displayed development16 scores.
    soft = [x for x in rows if x['run'].startswith('soft')]
    if len(soft) == 3:
        def rank(x):
            t = x['tune']
            return (t['precision'] >= .6 and t['recall'] >= .4, t['f1'], t['precision'])
        winner = max(soft, key=rank)['run']
        sigma_note = f'사전 고정 σ3종 중 tune8만으로 고른 조건은 {winner}. 개발16 수치로 다시 선택하지 않는다.'
    else:
        winner = None
        sigma_note = 'σ0.75/1.5/2.5초 비교 진행 중. 세 조건이 끝나면 tune8의 동일한 P/R/F1 규칙으로만 선택한다.'
    fig = H / 'figures' / 'overview.svg'
    fig.parent.mkdir(exist_ok=True)
    fig.write_text('''<svg xmlns="http://www.w3.org/2000/svg" width="1120" height="190" viewBox="0 0 1120 190"><rect width="1120" height="190" rx="20" fill="#f1f5f9"/><style>text{font-family:Pretendard,sans-serif;fill:#10283f}.label{font-size:18px;font-weight:700}.sub{font-size:14px}</style><path class="flow-line" d="M250 85H295 M515 85H560 M780 85H825" stroke="#2083a0" stroke-width="3"/><g data-step="1" data-label="원본 분할"><rect x="25" y="35" width="225" height="100" rx="12" fill="white"/><text class="label" x="45" y="70">22 fit / 8 tune</text><text class="sub" x="45" y="103">OOF 후보 · 원본별 분할</text></g><g data-step="2" data-label="가설 비교"><rect x="295" y="35" width="220" height="100" rx="12" fill="white"/><text class="label" x="315" y="70">가설을 바꿔 비교</text><text class="sub" x="315" y="103">표현 · 후보 · 학습목표</text></g><g data-step="3" data-label="개발 진단"><rect x="560" y="35" width="220" height="100" rx="12" fill="white"/><text class="label" x="580" y="70">개발16 진단</text><text class="sub" x="580" y="103">P/R · 누락 · 속도 · 메모리</text></g><g data-step="4" data-label="채택 보류"><rect x="825" y="35" width="270" height="100" rx="12" fill="#dcebf6"/><text class="label" x="845" y="70">검토 · 보류 · 다음 가설</text><text class="sub" x="845" y="103">test4 / 최종 평가 봉인</text></g><text class="sub" x="30" y="165">연구 종료 조건: 사용자 중단 지시 · 회차 완료는 연구 종료나 운영 채택을 뜻하지 않음</text></svg>''', encoding='utf-8')
    body = '''# 경계 자동 개선 연구 — 방법 전환과 실패를 함께 남기기

| 항목 | 내용 |
|---|---|
| 작성 · 상태 | 장효준 요청 · 2026-10-26 · 사용자가 멈추라고 할 때까지 연구 진행 |
| Jira | S15P31E109-193 · Story S15P31E109-31 · Epic S15P31E109-1 |
| 질문 | 낮은 비용으로 precision·recall·속도를 함께 개선할 수 있는가 |
| 대상 | 조리 영상 경계 후보 생성과 확인기; 의미 라벨 전체 정확도는 별개 |
| 정답 성격 | unreviewed_ai_only · 사람 검수 전 AI 참조 |
| 평가 층 | 후보 위치·누락·오탐; 운영 품질 확정 아님 |
| 판독 주체 | 고정 로컬 인코더 캐시와 학습한 소형 확인기 |
| 매칭 · 허용 오차 | 최대 개수 일대일 매칭 ±1/3/5초 · 주 지표 ±3초 |
| 예산 | RTX 5060 Laptop 8GB · 직접 API/RunPod 호출 0 · 사용자 중단까지 |
| 기준선 · 상한 | 차분 TCN: 개발 P53.03/R62.42/F157.35%; 후보 oracle은 실제 성능과 별도 |
| 개발 · 평가 분할 | TRAIN30 원본 중 fit22/tune8; fit22 내부 4fold OOF; 개발16 반복 노출; test4·최종 평가 봉인 |
| 코드 · 자료 | 각 run의 protocol·source snapshot·체크포인트 SHA·입력 SHA; overview_evidence.json |
| 모델 · 비용 | 신규 인코더 forward 없는 캐시 비교; 모델명/가중치 SHA는 각 protocol; 비용 청구액 미측정 |

![연구 흐름](figures/overview.svg)

## 요약

쉽게 말하면: 작은 모델로 후보를 다시 확인하면 기존 차분 기준선보다 개발 점수는 오르지만, 아직 precision과 재현율을 함께 만족하는 개선으로 확정할 수 없다. 무거운 영상 인코더나 큰 관계 학습기를 추가해도 자동으로 좋아지지 않았다. 실패한 방법도 그대로 보존하고 다음 가설을 바꾼다.

## 1. 질문과 범위

같은 방법에 토큰을 더 쓰는 방식 대신 표현, 후보 집합, 학습목표, 실행 방식으로 나눠 검증한다. 이 문서는 현재까지의 종합본이며 개별 run 원본을 덮어쓰지 않는다. 서버·DB·RunPod 변경은 수행하지 않는다. 첫 회차 종료 후 중단 공백이 있었으며 밤새 연속 실행했다고 주장하지 않는다.

## 2. 정답 자료

AI50 자료의 원본 단위 분할과 기존 유효구간 마스크를 유지한다. 사용자는 별도 개인 사람 검수16편을 초반32편에서 일관된 라벨을 모은 초기 개발 자료로 지정했다. 이16편은 기존 고정 모델의 전이 진단부터 별도로 진행하며 AI-only16편과 합산하지 않는다. 개인 검수·일관성 선별·과거 개발 노출을 표시하고 독립 최종평가로 주장하지 않는다. 연구/decisions의193_human_dev 보고서와 해당 raw run을 참조한다.

## 3. 방법과 비교 대상

차분 TCN의 OOF 후보 뒤에 소형 MLP를 붙인다. 전후2/4/8초 평균 거리·분산 등 요약 특징, 영상 내부 median/IQR 정규화, 의미 변화 후보 합집합, 공유 투영을 통한 전체 전후 벡터 관계 학습을 비교했다. 모든 방식은 미래 프레임을 보는 오프라인 방식이다. 새로운 방식에 맞춰 확인기를 재학습하며 과거 확인기를 다른 후보 분포에 그대로 붙이지 않는다.

MobileNetV3Small 576차원 가중치 SHA는 ENCODER_SHA.

InternVideo는 revliter/internvideo_next_large_p14_res224_f16, revision b14495944fe821fbc2fbdd7f01404508ba0d5a6f, 가중치 SHA 538d64384706e96b7b01844bd9debc8fe8f9e3c86ee0162d8d0cb51c28fea51d. Gemma는 google/embeddinggemma-2 revision 914f7f89142e33e77833254d9c9b90c3cef7303b. 전처리와 시간 창도 달라 순수한 아키텍처만의 비교는 아니다.

Gaussian 학습목표는 가장 가까운 경계까지 거리 d에 exp(-0.5×(d/σ)²)를 적용한다. 여러 경계의 합이 아닌 max와 같으며 원본 라벨은 수정하지 않는다. 동일한 BCE·학습량·seed·후보·평가/NMS 탐색을 유지한다. soft mass에 따라 실효 class weight도 바뀌므로 목표 폭만의 효과라고 단정하지 않는다. 이 방향은 [compressed-video GEBD 논문](https://arxiv.org/abs/2203.15336)의 경계 불확실성 아이디어에서 얻었으며 논문 재현은 아니다.

## 4. 측정 방법

선택은 tune8만 사용한다. 각 방법의 threshold/NMS 탐색 규칙은 동일하며 후보 누락 FN까지 전체 참조를 분모로 계산한다. 후보 oracle recall은 도달 가능한 상한이다. 합집합은 원본 sample index로 중복 제거하고 native union과 동일 개수 제한을 나눠 기록했다. 동일 개수 제한은 움직임 후보를 밀어낼 수 있다.

속도는 캐시 확인기와 파일 decode·인코더·모델 초기화 비용을 나눈다. 3편 측정은 서비스 SLA나 RunPod 분기 기준으로 쓰지 않는다. 아래 결과는 여러 방법에서 선택한 단일 seed 진단으로, 다중 탐색 편향이 있다.

## 5. 결과

'''+table+'\n'+sigma_note+'''

MobileNet 파일 처리3편의 가중 RTF는0.067814였다. 모델 초기화는 제외했지만 입력 layout/shape의 첫 실행 비용이 섞여 짧은 영상 RTF는3.21이었다. 별도 새 프로세스 인코더 실험에서 입력과 같은 channels_last warmup 및 고정32개 padding을 적용하면 초기화+warmup+첫 인코더가18.38초→6.35초였으나, steady 인코더 p50은0.0423초→0.0470초로 빨라지지 않았다. 순차 실험의 driver cache는 초기화하지 않았다. 이 인코더 단독 측정으로 운영 속도를 확정하지 않는다.

후속 실제 파일 재측정 speed_fixed32_v1에서는 동일3편 가중 RTF0.050657, 처리시간은2.17초 영상0.235초·86초 영상4.198초·1222.3초 영상61.951초였다. 모델 로드+warmup7.880초는 별도다. 모든 영상의 timestamp·임베딩·차분이 기존 캐시와 정확히 같고 최종 경계도 기존 가변 배치와 같았다. 차가운 OS/드라이버 캐시를 보장하지 않으므로 3편 조건에서의 개선으로 한정한다.

BF16은 이 소형 모델에서 더 느리고 출력도 달라 보류했다. CPU FP32 인코더도 측정했으며 선택은 워커 상주 여부와 전체 처리량을 함께 봐야 한다. 원본 속도 영수증은 mobile_context/runs/backend_v1 및 backend_isolated_v1에 있다.

## 6. 무엇을 놓쳤나

| 사례 | 관찰 | 원인 분류 | 해석 |
|---|---|---|---|
| 전체 벡터 관계 학습 | 개발 재현율 급락 | 기타 | 작은 원본 수에서의 과적합·분포 이동 가능성. 사람이 원인 확정 전 가설로 유지 |
| 의미 후보 합집합 | 후보 oracle 상승, 최종 precision 하락 | 기타 | 후보를 늘리는 것과 좋은 최종 경계를 고르는 능력이 다름 |
| 검수 자료 | 최종6과 구분 미확인 | 기타 | 개발 성능 확정에 사용 보류 |

고정 MobileNet m001의 최종 FN110을 가까운 후보의 도달 여부로 나누면 확인기 threshold 거절62·3초 이내 proposal 없음19·최종 후보는 있지만 일대일 매칭 경쟁28·NMS 제거1이었다. 별도로 최대 일대일 TP는 raw proposal271→threshold219→local peak219→최종212이며 참조는322개다. 두 통계는 다른 정의다. 거절62를 threshold만 낮추면 회복될 TP나 독립적인 인과 기여로 해석하지 않는다. FP169도 미검수 AI 참조와 불일치한 것이며 사람 판정 모델 오류로 확정하지 않는다. error_audit_v1에 원본 offset·시각·후보 점수를 저장했다.

후보 균등 학습의 fit22 원본 중 후보가 있는 원본은20개이고 최대 원본 점유율12.03%였다. 원본 균등 추출은 긴 영상 지배를 확정해서 적용한 것이 아니라 가설 검증이다. 기대 양성 비율도33.81%→38.03%로 달라지므로 순수한 길이 효과로 단정하지 않는다. obal_v2의 탐색 중 다른 진단 GPU 작업이 잠깐 겹쳐 그 run의 속도 영수증은 전용 성능 측정으로 사용하지 않는다.

Stage1 후보 점수 중앙값은 fit22 OOF0.6200·tune8 0.6623·개발16 0.6219였다. 이 점수 요약만으로 큰 OOF 점수 분포 이동을 주원인으로 확정할 수 없어 무작정 score 입력을 빼는 실험은 진행하지 않았다. score_shift_v1의 in-sample 값은 진단용이며 확인기 학습이나 성능 평가에 사용하지 않았다.

## 7. 다음 단계에 주는 것

σ3종은 사전에 고정하고 tune8만으로 선택한다. soft target mass·hard 양성 수·FP/분·±1/3/5초 성능·짧은 경계 누락을 함께 기록한다. 이후 모델 확장보다 잘못 버리는 후보와 오탐 사례를 구분한다.

실제 verifier_fit 함수에 synthetic128 후보/400step을 넣고200step 저장 직후 의도적으로 중단한 뒤 재개했다. 중단 없는400step과 weight·optimizer·NumPy/CPU/CUDA RNG·normalizer·step·예측이 비트 단위로 같았다. resume_check_v1에 이어 resume_guard_v3에서 입력·설정·소스·환경 guard와 변경된 target/config 거절도 확인했다. source introspection에서 실패한 v2를 보존했다. 실영상 전체 회차·OS crash·다른 환경까지 검증한 것은 아니다. 새 run은 보고서 생성 성공 후 회차 COMPLETE를 기록하도록 순서를 바꿨다.

기존 TRAIN37.5초 요리 대화의3개 연속 batch를 유지한 채 추가1회 의미 요약을 받았다. 재료 전환4개와 반복 국물 붓기 병합을 제안했고 연속 구간·시각 구조 검사는 통과했다. 새 이미지나 참조 경계는 공급하지 않았으며 미검수 AI 제안이다. 요청은 gemini-3.8-flash/medium, 실제 모델은 CLI에서 미보고되어 unknown으로 남겼다. 독립 batch 대비 우월성이나 긴 영상 정확도를 검증한 결과는 아니다. video_context/agy/semantic_summary_001에 prompt·raw·이전 문맥 hash를 보존했다.

전역 구간화는 TRAIN22의 유효 특징만으로16차원 PCA를 적합하고, 구간 내 SSE+내부 cut 수×벌점을 최소화한다. 표준 KTS 재현은 아니다. 첫 벌점 grid의 tune8 최선이 최저 벌점에 걸려, 개발 점수를 읽기 전에 더 낮은 grid를 고정했다. 합계20조건이며 개발 노출은 두 회차다. 최소 구간1/2sample, 유효성 공백·1.5초 초과 시각 gap은 별도 block, 오른쪽 구간 첫 sample을 cut으로 쓴다. DP cut을 local-peak NMS에 넣어 이웃 경계를 소실시키지 않는다. O(N²×16) 시간·O(N×16) 메모리이며 file decode/encoder 비용은 포함하지 않는다. DP resume는 지원하지 않고128행마다 사용자 중단을 확인한다. 초기 실행은 Windows 경로 길이로 snapshot에서 실패해 보존하고 다음 run으로 진행했다.

다른 로컬 세션과 평가·출처·DB 계약을 논의한다. 진미리에게 지금 전달하거나 서버를 수정하지 않고, 의미 있는 결론만 인프라 세션에 전달한다. agy는 기존 연구 대화 문맥을 유지하며 실험마다 새 호출을 만들지 않는다.

## 8. 한계

미검수 AI 참조·반복 노출·단일 seed·소규모 원본에서의 과적합 가능성이 크다. 확인기 precision60%/recall40%는 탐색용 제안 기준이다. 사용자가 정한 운영 합격선은 아직 없다. 기반 loader가 불필요한 Gemma 캐시도 읽는 의존성은 남아 있어 운영 구현에서는 제거해야 한다.

agy 사용량은 누적 스냅샷이므로 호출별 값을 단순 합산하면 과대계산한다. 정정 v2는 첫 관측 baseline 미상·reset/순서 모호성을 보존하고 cache read를 별도 기록한다. v3는 후속 요약 영수증과 안전한 정수 합 검증을 추가했다. 처리 토큰과 청구액을 동일하게 보지 않는다. context_confirm/usage_correction.json(v2) 및 usage_correction.v3.json을 참조한다.

## 9. 재현

기존 attention runtime venv Python으로 각 run.py/pair.py/soft_target.py를 실행한다. 같은 run ID는 재사용하지 않는다. protocol 입력 SHA·source snapshot·weight/cache SHA로 종속성을 확인한다. overview.py는 완료 영수증만 읽어 이 종합본과 overview_evidence.json을 다시 만든다. 각 run의 자동 보고서에 남은 공통 템플릿 설명보다 실제 protocol과 이 종합본의 방법 설명을 우선한다.

## 10. 정정 이력

| 날짜 | 바꾼 것 | 이유 | 수치·판단 영향 |
|---|---|---|---|
| 2026-10-26 | 연속 연구 종합본 신설 | 방법 전환·탈락 근거 보존 | 기존 raw run 변경 없음 |
| 2026-10-26 | 종료 조건 사용자 중단으로 변경 | 사용자 명시 지시 | 회차 완료 후 연구 계속 |
| 2026-10-26 | agy 누적 사용량 정정 문서 연결 | 누적 스냅샷 합계 오류 | 청구액 및 호출별 사용량 미상 유지 |
'''
    # Exact encoder identity, not a manually copied shorthand.
    mobile_sha = read(M / 'runs/mobile_v1/protocol.json')['encoder_weights_sha256']
    body = body.replace('ENCODER_SHA', mobile_sha)
    if stopped:
        body=body.replace('사용자가 멈추라고 할 때까지 연구 진행','사용자 요청으로 연구 중단 · Git 인계')
        body+='\n최신 중단/인계: 사용자 요청으로2026-10-26 08:41 KST에 연구를 중단했다. 추가 실행 없이 완료 자료를 정리한다. [최종 인계와 사람 검수 결과](../20261026_S15P31E109-193_human_dev/HANDOFF.md)를 참조한다.\n'
    (H / 'overview_evidence.json').write_text(json.dumps({'research_state': 'paused_by_user' if stopped else 'active', 'stop_condition': 'explicit_user_stop',
        'rows': rows, 'soft_grid_tune_only_winner': winner, 'evidence': evidence}, ensure_ascii=False, indent=2), 'utf-8')
    (H / 'method_registry.json').write_text(json.dumps({'research_state':'paused_by_user' if stopped else 'active','methods':registry,
        'execution_methods':[{'method':'fixed32 channels_last matched warmup','status':'3-file measured candidate, RGB-derived features and final boundaries identical'},
                             {'method':'persistent cooking-context summary','status':'one TRAIN clip structural probe only'},
                             {'method':'NVDEC hardware decode','status':'2-profile RGB/PTS exact decode-only pilot completed; no full-model route adoption'}]},ensure_ascii=False,indent=2),'utf-8')
    local = H / 'research_report.md'
    decision = R / 'research/decisions/20261026_S15P31E109-193_video_context.md'
    local.write_text(body, 'utf-8')
    decision_body=body.replace('](figures/', '](' + '../../' + H.relative_to(R).as_posix() + '/figures/')
    decision_body=decision_body.replace('](../20261026_S15P31E109-193_human_dev/','](../../experiments/boundary_detection/20261026_S15P31E109-193_human_dev/')
    decision.write_text(decision_body, 'utf-8')
    for path in [local, decision]:
        subprocess.run(['node', 'tools/reports/md_report/check.js', str(path), '--strict'], cwd=R, check=True)
        subprocess.run(['node', 'tools/reports/md_report/build.js', str(path), '--html'], cwd=R, check=True)


if __name__ == '__main__':
    main()
