"""Publish the human-development transfer diagnostic with the shared renderer."""
import json
from pathlib import Path
import subprocess

H=Path(__file__).resolve().parent;R=H.parents[2]


def read(p):return json.loads(p.read_text('utf-8'))


def main():
    out=H/'runs/frozen_v3'
    protocol=read(out/'protocol.json')
    done=(out/'completion.json').exists()
    progress=read(out/'progress.json')
    table='| 모델 | P (%) | R (%) | F1 (%) | FP/분 | 짧은 경계 누락 (%) | 반복 수 · 범위 |\n|---|---:|---:|---:|---:|---:|---|\n'
    secondary='전체16편 평가 완료 전에는 부분 점수를 계산해 모델을 고르지 않는다.'
    speed='실제 decode PTS·파일 OID·메모리·단계별 시간은 영상별 영수증에 순서대로 저장 중이다.'
    if done:
        result=read(out/'results.json');sensitivity=read(out/'label_change_only_sensitivity.json');runtime=read(out/'speed.json')
        for key,label in [('baseline','고정 차분 TCN'),('mobile','고정 MobileNet 확인기')]:
            value=result[key];v=value['micro']['3']
            short='해당 없음' if value['short_omission_rate'] is None else f"{100*value['short_omission_rate']:.2f}"
            table+=f"| {label} | {100*v['precision']:.2f} | {100*v['recall']:.2f} | {100*v['f1']:.2f} | {value['fp_per_eligible_minute']:.3f} | {short} | 1회·사람검수 개발16 |\n"
        secondary='동일 문구 인접 경계를 제외한 사전 고정 민감도 분석(주 결과를 교체하지 않음):\n\n'
        secondary+='| 모델 | 참조 수 | P/R/F1 ±3초 (%) | 반복 수 · 범위 |\n|---|---:|---:|---|\n'
        for key,label in [('baseline','차분 TCN'),('mobile','MobileNet 확인기')]:
            v=sensitivity[key]['micro']['3'];values='/'.join(f'{100*v[k]:.2f}' for k in ['precision','recall','f1'])
            secondary+=f"| {label} | {v['tp']+v['fn']} | {values} | 1회·고정 예측 |\n"
        speed=f"전체 경로 가중 RTF {runtime['weighted_rtf']:.6f}. 모델 로드+warmup {runtime['startup_model_load_and_warmup_s']:.3f}초는 별도다. hash 재검산·특징 캐시 저장 시간도 RTF에서 제외했다. 차가운 OS/driver 캐시는 보장하지 않았으며 해당16편의 관측값이다."
    else:
        table+='| 두 고정 모델 | 진행 중 | 진행 중 | 진행 중 | 미산출 | 미산출 | 완료 전 |\n'
    follow=H/'runs/frozen_followup_v1'
    if (follow/'completion.json').exists():
        extra=read(follow/'results.json')
        table+='\n사전 등록한 보조 비교(주 비교를 교체하지 않음):\n\n'
        table+='| 방식 | P/R/F1 ±3초 (%) | 짧은 경계 누락 (%) | 반복 수 · 범위 |\n|---|---:|---:|---|\n'
        for name,label in [('original_balance','원본 균등'),('soft150','soft σ1.5'),('global_segments','전역 DP')]:
            r=extra[name]['candidate'];v=r['micro']['3'];values='/'.join(f'{100*v[k]:.2f}' for k in ['precision','recall','f1'])
            short='해당 없음' if r['short_omission_rate'] is None else f"{100*r['short_omission_rate']:.2f}"
            table+=f'| {label} | {values} | {short} | 1회·AI tune8에서 고정 |\n'
    if done:
        table+='\n허용 오차별 주 비교:\n\n| 모델 | 허용 오차 | P/R/F1 (%) | 반복 수 · 범위 |\n|---|---|---:|---|\n'
        for name,label in [('baseline','차분 TCN'),('mobile','MobileNet')]:
            for tolerance in ['1','3','5']:
                v=result[name]['micro'][tolerance];values='/'.join(f'{100*v[k]:.2f}' for k in ['precision','recall','f1'])
                table+=f'| {label} | ±{tolerance}초 | {values} | 1회·고정 예측 |\n'
    if (H/'figures/fixed_precision_recall.svg').exists():
        table+='\n![두 개발 자료의 고정 조건별 precision과 recall](figures/fixed_precision_recall.svg)\n\n그림 2. 서로 다른 참조 자료를 분리해 표시했다. 점은 고정 조건이며 PR curve나 독립 검증이 아니다. 점선은 탐색용60/40 제안선이다.\n'
        table+='\n![짧은 구간 경계 누락](figures/short_boundary_omission.svg)\n\n그림 3. 3초 이하 구간에 닿는 참조 경계의 누락을 같은 규칙으로 비교한다.\n'
    body='''# 초기 사람 검수16편 — 기존 모델은 실제 검수 기준에서도 통하는가

| 항목 | 내용 |
|---|---|
| 작성 · 상태 | 장효준 요청 · 2026-10-26 · STATUS |
| Jira | S15P31E109-193 · Story S15P31E109-31 · Epic S15P31E109-1 |
| 질문 | AI 초안으로 고른 기존 모델이 초기 사람 검수 자료에 전이되는가 |
| 대상 | Dataset manifest 개인 검수16편·302구간·4409.305초 |
| 정답 성격 | human_reviewed_personal · 개인 검수 완료, 팀 합의 라벨과 구분 |
| 평가 층 | 시간 경계 탐지 · 자유 문구 의미 일치 정확도는 측정하지 않음 |
| 판독 주체 | 기존 고정 차분 TCN·고정 MobileNet 대조 확인기 |
| 매칭 · 허용 오차 | 최대 개수 일대일 ±1/3/5초 · 주 지표 ±3초 |
| 예산 | RTX 5060 Laptop 8GB · 직접 API/RunPod 호출0 · 이 자료에 새 학습0 |
| 기준선 · 상한 | AI tune8에서 고정된 차분 TCN 및 MobileNet m001 · 사람 자료에서 재선택하지 않음 |
| 개발 · 평가 분할 | 사용자가 초반 개발/검수 자료로 지정한16편; split 원본은 unassigned 유지; 독립 최종평가로 사용하지 않음 |
| 코드 · 자료 | frozen_v3 protocol·source·manifest snapshot·추출 feature SHA·영상 OID·실패 영수증 |
| 모델 · 비용 | 고정 FP32 MobileNetV3Small576·가중치 SHA와 checkpoint SHA를 protocol에 보존 |

![평가 흐름](figures/human_flow.svg)

## 요약

쉽게 말하면: AI가 만든 라벨 점수만 올리는 연구에서 벗어나, 사람이 검수한 초기 자료에서도 기존 모델을 같은 기준으로 점검한다. 모델을 먼저 고정하고16편을 끝까지 평가한 뒤 결과를 본다. 이 자료는 앞으로 개발에 사용하는 자료이며 최종 성능을 보장하는 독립 시험은 아니다.

## 1. 질문과 범위

사용자는16편이 초반32편에서 일관된 라벨을 모은 자료라고 설명하고, 초기 사람 검수에 활용하도록 지정했다. 일관성이 높은 사례를 선별한 편향을 함께 기록한다. 원본 라벨·manifest·개인 검수 기록은 변경하지 않는다. 새 모델 학습이나 threshold 조정을 이 회차에서 하지 않는다.

## 2. 정답 자료

manifest SHA는 MANIFEST_SHA. 영상은 전체 OID로, 라벨은 annotation SHA로 연결한다. CSV/review/audit의 해시를 확인하고 JSON의 media SHA·author·completed·각 reviewed와 CSV를 대조한다. CSV 내보내기 반올림 때문에 JSON과 시각이 소수점 아래에서 다를 수 있어 기존 저장소 검증기의0.0011초 허용차를 적용한다. 이는 파일 간 일관성 검사용이며 경계를 다시 반올림하거나 평가 허용 오차를 바꾸는 규칙이 아니다.

모든 영상 실파일 SHA도 다시 계산한다. 출처 URL 미상11편은 독립 촬영이라고 가정하지 않는다. 기존 연구에서도 쓰인 자료이므로 역사적 개발 노출이 있는 자료로 기록한다. 먼저 실패한 두 attempt에서도 참조 CSV는 읽었으며, 지표를 만들지 않았다는 이유로 미노출이라고 기록하지 않는다.

## 3. 방법과 비교 대상

차분 TCN 및 MobileNet m001의 checkpoint·정규화·threshold·NMS·2초 문맥을 AI-only tune8 선택 상태 그대로 사용한다. 전체 파일에서 FFmpeg의 실제 PTS로1fps를 추출하고224×224 letterbox, 지역 차분45개, FP32 MobileNet 특징576개를 만든다. fixed32·channels_last 입력과 같은 warmup을 적용하고 마지막 batch padding 결과는 버린다. 새 encoder 가중치 다운로드는 없다.

## 4. 측정 방법

CSV의 서로 붙어 있는 구간 사이 경계를 주 참조로 쓰며 같은 문구라도 명시된 내부 구간 경계는 보존한다. clip 맨 앞·끝은 참조에서 제외한다. 미라벨 gap은 negative로 취급하지 않는다. 특징의 이전/현재 sample PTS 전체 support가 라벨 구간 합집합 안에 있어야 평가한다. 시간은 clip 상대 초로 유지하고 원본 source offset은 manifest에서 함께 보존한다.

같은 문구가 인접한 경계를 제외한 민감도 분석은 별도로 고정해 보고하며 더 좋은 결과로 주 정의를 바꾸지 않는다. ±1/3/5초·FP/평가 가능 분·짧은3초 이하 구간 경계 누락을 함께 저장한다. 영상 누락/실패도 전체16편 분모에서 없애지 않는다.

## 5. 결과

RESULT_TABLE

SECONDARY

SPEED

## 6. 무엇을 놓쳤나

| 사례 | 관찰 | 원인 분류 | 해석 |
|---|---|---|---|
| 사람 검수와 AI 초안 | 두 자료는 라벨 세밀도와 출처가 다를 수 있음 | 기타 | 점수 차이를 인코더 효과 하나로 설명하지 않음 |
| 같은 문구의 내부 경계 | 원문에 별도 구간으로 존재 | 정답 모호 | 주 결과 보존 후 민감도 별도 보고 |
| 입력 사전 검증 실패 | CSV 소수 정밀도·import dependency | 기타 | 예측 전 실패를 보존하고 다음 run으로 진행 |

## 7. 다음 단계에 주는 것

고정 모델의 전이 성능을 확인한 뒤 후보를 못 만든 경우와 확인기가 버린 경우를 나눈다. 향후16편으로 학습·보정한다면 원본/촬영 그룹을 함께 묶고 추가 개발 노출로 기록한다. 이 회차 점수로 바로 운영 모델을 승격하지 않는다. 사용자가 멈추라고 할 때까지 다른 방법을 계속 검증한다.

추가 원본 균등·soft σ1.5·전역 DP 세 방식은 사람 평가의 주 결과가 생성되기 전에 조건과 blob/source SHA를 고정했다. 사람 참조 자체는 이미 읽었으므로 미노출 시험이라고 부르지 않는다. 등록 시 부모 완료 개수는 snapshot을 남기지 않아 unknown이며, current 모델의 per-video 품질 지표를 등록 전에 열람하지 않았다는 도구 이력을 addendum에 분리 기록했다. 추가 방식은 보조 비교이며 더 잘 나오는 방식으로 주 비교를 교체하지 않는다.

## 8. 한계

개인 검수는 팀 합의 라벨이 아니며, 일관된16/32 선별과 출처 미상으로 대표성·독립성이 제한된다. 자유 문구 라벨의 의미 일치 기준은 아직 정하지 않았다. GPU 실행은 다른 실험과 겹치지 않게 했지만 노트북의 모든 백그라운드 부하는 통제하지 않았다. 진행 확인·사용자 중단 점검은 영상 사이 안전점에서 수행하며 FFmpeg decode 중 전체 작업 재개 checkpoint는 없다. 완료된 feature 캐시는 보존한다.

## 9. 재현

attention runtime venv의 Python으로 evaluate.py --run 새ID를 실행한다. 같은 run ID는 덮어쓰지 않는다. frozen_v1은 CSV/JSON exact-float 비교에서, frozen_v2는 추출기의 prepare_data import 누락으로 예측 전에 실패했다. 원문 failure와 해당 source를 보존했다. frozen_v3의 모든 영상 SHA/feature SHA와 고정 모델 identity를 확인한다. report.py는 이 회차의 원본 영수증만 읽어 문서를 생성한다.

## 10. 정정 이력

| 날짜 | 바꾼 것 | 이유 | 수치·판단 영향 |
|---|---|---|---|
| 2026-10-26 | 사람 검수16편을 초기 개발 자료로 지정 | 사용자 명시 답변 | 최종 독립평가와 구분 |
| 2026-10-26 | CSV/JSON 시각 일치 허용차0.0011초 적용 | 저장소 기존 검증 규칙과 통일 | 원본 CSV 시각·평가 ±1/3/5초 불변 |
'''
    stopped=(H/'research_stop.json').exists()
    body=body.replace('STATUS',('평가 완료·사용자 요청으로 연구 중단' if stopped else '평가 완료·연구 진행 중') if done else f"평가 진행 중·현재{progress.get('completed',0)}/16편")
    if stopped:
        body=body.replace('사용자가 멈추라고 할 때까지 다른 방법을 계속 검증한다.','사용자 요청으로 연구를 여기서 중단했다. 추가 학습·모델 호출·실험은 재개 지시 전까지 수행하지 않는다.')
    hardware=H/'runs/decode_hw_v1/completion.json'
    if hardware.exists():
        rows=read(hardware)['records']
        note='\n\n중단 전에 끝난 별도 decode-only pilot은 두 영상에서 모든 RGB 바이트와 PTS가 일치했다. '
        for id in ['sha256-03c4a9ca683f','sha256-07562391322b']:
            group={r['policy']:r for r in rows if r['video_id']==id}
            note+=f"{id}: 소프트웨어 {group['software']['decode_s']:.3f}초→CUDA에서 선택 후 전송 {group['cuda_select_then_download']['decode_s']:.3f}초. "
        note+='전체 모델 경로 재측정이나16편 일반화는 하지 않았으며 운영 반영하지 않았다.'
        body=body.replace('SPEED','SPEED'+note)
    body=body.replace('MANIFEST_SHA',protocol['manifest_sha256']).replace('RESULT_TABLE',table).replace('SECONDARY',secondary).replace('SPEED',speed)
    fig=H/'figures/human_flow.svg';fig.parent.mkdir(exist_ok=True)
    fig.write_text('''<svg xmlns="http://www.w3.org/2000/svg" width="1120" height="170" viewBox="0 0 1120 170"><rect width="1120" height="170" rx="18" fill="#edf3f7"/><style>text{font-family:Pretendard,sans-serif;fill:#10283f;font-size:16px}.title{font-size:19px;font-weight:700}</style><path class="flow-line" d="M245 75H295 M515 75H565 M785 75H835" stroke="#2083a0" stroke-width="3"/><g data-step="1" data-label="사람 검수16"><rect x="25" y="25" width="220" height="95" rx="12" fill="white"/><text class="title" x="45" y="60">개인 사람 검수16편</text><text x="45" y="91">CSV · review · 영상 SHA</text></g><g data-step="2" data-label="모델 고정"><rect x="295" y="25" width="220" height="95" rx="12" fill="white"/><text class="title" x="315" y="60">기존 모델 고정</text><text x="315" y="91">추가 학습 · 재선택 없음</text></g><g data-step="3" data-label="파일 처리"><rect x="565" y="25" width="220" height="95" rx="12" fill="white"/><text class="title" x="585" y="60">실제 PTS로 추출</text><text x="585" y="91">전체 파일 · 문맥 확인</text></g><g data-step="4" data-label="개발 진단"><rect x="835" y="25" width="260" height="95" rx="12" fill="#deebf7"/><text class="title" x="855" y="60">개발 성능 · 실패 진단</text><text x="855" y="91">P/R · 속도 · 짧은 경계</text></g><text x="30" y="149">초기 개발 자료로 사용 · 같은 문구 경계의 민감도 분석 별도 · 독립 최종평가 아님</text></svg>''','utf-8')
    local=H/'report.md';decision=R/'research/decisions/20261026_S15P31E109-193_human_dev.md'
    local.write_text(body,'utf-8')
    decision.write_text(body.replace('](figures/','](../../'+H.relative_to(R).as_posix()+'/figures/'),'utf-8')
    for f in [local,decision]:
        subprocess.run(['node','tools/reports/md_report/check.js',str(f),'--strict'],cwd=R,check=True)
        subprocess.run(['node','tools/reports/md_report/build.js',str(f),'--html'],cwd=R,check=True)


if __name__=='__main__':main()
