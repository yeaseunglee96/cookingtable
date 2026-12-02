# RTX 5060에서 정밀도·속도를 함께 제한하는 자동 연구

Jira: [S15P31E109-193](https://ssafy.atlassian.net/browse/S15P31E109-193), 대표 Story S15P31E109-31, Epic S1.

2026-10-26 사용자 요청: 로컬 GPU로 후보를 탐색하고 방법·벤치마크·문서·Jira를 남긴다. 최대07:00 KST까지, 유료 API 직접호출과 RunPod 사용 없이 agy 동일 대화로 문맥을 유지한다. 시간 한도는 목표 실행 시간이 아니며 후보 소진·정체 시 조기 종료한다.

## 현재 실행

- [본 실행 보고서](runs/night_v1/report.html), 원고 report.md
- runs/night_v1/progress.json, results.json, selection_freeze.json, audit.json, replicates.json, verification.json, completion.json
- 후보별 trials/trialNNN/checkpoint.pt, receipt.json, scores.npz, selection.json
- 방법론 제안/기각 근거: runs/night_v1/methods.json 및 agy/research/turnNNN/parsed.json

## 실험 계약

기존 캐시는 읽기 전용. AI50 TRAIN30원본을22학습/8탐색으로 고정하고, 기존 validation16원본은 선택 고정 후 감사한다. test4와 최종 평가셋은 제외한다. 과거 AI50 validation은 이미 과거 연구에 노출된 자료이므로 독립 최종 일반화 점수로 해석하지 않는다. preflight_v2도2후보의 감사 경로를 확인했으며 이 이력은 보존한다.

참조는 **미검수 AI 초안**. 연구 조언과 영상 관찰을 정답으로 편입하지 않는다. precision/recall/F1 ±1·3·5초, FP/유효분, 짧은 구간 경계 누락, 파라미터 수, 학습시간, VRAM 및 warm cached-head RTF/p50/p95를 남긴다. full pipeline latency(디코딩·인코더·파일IO)는 미측정으로 남기며 캐시 속도와 혼동하지 않는다.

에이전트 제안 탐색조건은±3초 P≥60%, R≥40%, cached-head RTF≤0.1. 사용자 확정 운영조건이 아니며 전체속도/사람정답 검증 없이 운영 승격하지 않는다. 이 조건을 통과하지 못하면 승격 없음. 새로운 방법은 제한된 특징 조합·폭·시간문맥·손실함수 후보 안에서 제안하고, 임의 코드 생성·무제한 탐색은 하지 않는다.

## agy 문맥

요청 모델은 workspace .env의 gemini-3.8-flash/medium을 검증하고 CLI 선택 gemini-3.8-flash-medium으로 요청한다. 응답이 실제 모델/생각수준을 보고하지 않으면 unknown을 유지한다. API키는 agy 프로세스로 넘기지 않는다. 모델 폴백은 없다.

`preflight/research/`에서 동일 conversation_id의 이전 표식 회상을 확인했다. `context_probe/`에서는 TRAIN 37.5초 클립을1fps로14초씩3묶음 읽었으며 같은 대화 ID와 누적 요리 맥락을 보존했다. 전체 원본 영상의 맥락 검증이나 라벨 품질 개선의 증거는 아니다. 이미지 접근 선언은 모델 보고이며 독립 사람 검수와 구분한다.

문맥 유지가 토큰 무료화를 뜻하지 않는다. provider가 보고한 total_tokens와 cache_read_tokens는 별도 기록한다. 사전 문맥검증5회가 총 reported total 175832 tokens를 사용해 추가 이미지 전수검수를 중단했다. 본 연구를 포함한 reported-total 예산은240000, 호출12회, 다음 호출 예상 여유분을 확인하고 부족하면 agy 추가호출 없이 유한 로컬 후보를 마친다. 이 예산은 요청전 추정/호출후 검사이므로 단일 응답이 예상보다 크면 초과 가능하며 실제값을 보존한다. 미측정 사용량을0으로 기록하지 않는다.

## 재현

저장소 루트에서:

```powershell
& experiments/boundary_detection/20261023_attention_transition/runtime/venv/Scripts/python.exe experiments/boundary_detection/20261026_S15P31E109-193_local_research/test_contracts.py
& experiments/boundary_detection/20261023_attention_transition/runtime/venv/Scripts/python.exe experiments/boundary_detection/20261026_S15P31E109-193_local_research/run.py --run 새이름
```

07:00 이후에는 날짜/실행계획을 사용자와 새로 정해야 한다. 재실행은 새 run ID만 사용한다. STOP 파일을 만들면 다음 안전 경계에서 중단한다. 실행 중 전원절전만 억제하고 종료 시 복구한다. 시스템 보안/방화벽/서버 설정은 변경하지 않는다.

## 설치·제거 판단

현재 torch2.11.0+cu128와 NumPy/SciPy/OpenCV/Pillow, agy 기존 설치로 실행한다. 신규 패키지 설치0. attention/임베딩/차분의 제거 여부는 실제 후보결과를 보고 제안만 남기며 기존 모델·가중치·라이브러리는 삭제하지 않는다.

## 1차 결과 (2026-10-26 01:08 종료)

14후보와 추가 seed 2개를 검증했다. 선택 후보는 차분 기준선 자체이며 다른 후보의 개선은 확인되지 않았다. 검증16원본 감사 ±3초 P0.5303/R0.6242/F1 0.5735로, 제안 precision0.60 미달이어서 운영 채택을 보류했다. 입력파일부터 시작한 차분 기준선 3클립의 길이 가중 RTF0.05087이며, 모든 특징과 의미 판독을 포함한 전체 서비스 속도는 아니다. 실제 agy7회 reported total244220/cache-read별도143507을 기록하고 추가 호출을 중단했다. 초기240000 예측예산을 마지막 응답이4220초과한 사실도 보존했다. 현재 GPU학습·agy 실행은 종료됐다. 07시까지 백그라운드 연구가 계속되는 것은 아니다.

[방법론 결정문](../../../research/decisions/20261026_S15P31E109-193_local_research.html), benchmark.csv / method_registry.json / usage_summary.json / speed_probe.json을 참조한다.


2026-10-26 사용자 요청으로 연구를 중단했습니다. 최신 결과·범위·잔여 사항은 [193 최종 인계](../20261026_S15P31E109-193_human_dev/HANDOFF.md)를 참조하세요. 원본 run 영수증은 당시 상태 그대로 보존합니다.
