## 문제와 범위

Jira [S15P31E109-776](https://ssafy.atlassian.net/browse/S15P31E109-776). 학습한 Qwen3.5-27B의 범용성을 미노출 채널에서 실제로 재기 위해, 4-20의 잠금 59클립·12개 YouTube 채널과 이미 저장한 Sonnet 답을 동일한 3초 간격으로 사용했다. 서빙·배포는 이 MR 범위가 아니다.

## 전후 동작과 사전 판정

- 전: 4-22의 학습 27B가 새 채널에서 기존 절반 모델보다 나은지 직접 측정되지 않았다.
- 실행 전 고정: 59클립 완주 및 Sonnet 재료 이름 일치율 0.684 이상이면 후속 범용성 학습 후보로 검토. 포드 150분·$8 이내.
- 후: 59/59 완주, 누락·실패 0. 학습 27B **6,644/11,004=0.604**, 기존 절반 모델 **7,304/11,004=0.664**. 차이 −0.060, 클립 단위 쌍체 부트스트랩 95% 구간 [−0.124, −0.005]. 기준 0.684 미달.
- 사후 채널 단위 점검: 12채널 가운데 큰 두 채널이 분모의 63.7%다. 채널을 묶음으로 재표집하면 같은 차이의 95% 구간은 [−0.106, +0.014]다. 관측된 하락과 사전 기준 실패는 유지되지만, 새 채널 집단 전체의 열세 확정으로 해석하지 않는다.
- 사후 원인 진단: `seaweed`↔`nori`, `green onion`↔`scallion` 표기를 두 모델에 똑같이 맞춰도 0.674 대 0.705(차이 −0.031). 이 값은 원래 사전 판정을 대체하지 않는다. 빈 object와 재료·도구 혼동도 있다.
- Runpod A100 80GB PCIe 표시 가격 $2.09/시간, 생성~판독 완료 약 25분으로 비용 약 $0.87 추정(실청구 미조회). 새 유료 모델 API 0. 포드는 DONE·read_rc_0 후 삭제됐고 별도 볼륨에도 결과가 남았다.

```mermaid
flowchart LR
  A[4-20 잠금 59클립 사진] --> C[4-20 read_locked.py]
  B[4-22 LoRA + Qwen3.5-27B] --> C
  C --> D[59개 원본 판독 JSON]
  D --> E[score.py + 4-20 agree.py]
  F[보관 Sonnet 답·절반 모델 답] --> E
  E --> G[agreement.json: 사전 기준 미달]
  D --> H[이름·공백 사후 진단]
```

## 파일·함수 읽기 순서

1. `PREREG.md`: 입력·기준·비용 상한.
2. `pod/start.sh`와 `launch.py`: 고정 어댑터 해시, 잠금 입력, vLLM 설정, 자가 종료.
3. `score.py`의 `main()`: 원래 `agree.clip_tally`를 재사용하고 59클립·11,004 분모·기준 모델 점수를 검사한다.
4. `results.md`, `agreement.json`: 주 결과·채널별 비교·비용·한계.
5. `diagnose_names.py`, `name_mismatches.json`, `alias_sensitivity.py`, `alias_sensitivity.json`, `channel_sensitivity.py`, `channel_sensitivity.json`: 사후 이름 표기·대상 필드·채널 단위 불확실성 진단.
6. `runs/20261113_run1/{manifest.json,teacher/,baseline_half/,out/locked/,logs/}`: 각 단계의 보관 입력·원답·사용량·시간 기록.

## 실제 검증과 한계

저장된 59개 답으로 `score.py`, `diagnose_names.py`, `alias_sensitivity.py`, `channel_sensitivity.py`를 재실행했다. 원래 4-20 절반 모델 7,304/11,004와 4-27 학습 모델 6,644/11,004를 확인했다. Sonnet 답과의 일치율은 사람 정답 정확도가 아니다. 모델 크기와 학습 여부가 함께 달라 이번 차이를 LoRA 단독 효과로 단정하지 않는다. 채널 단위 점검은 사후 민감도이며 잠근 59클립에서 사후 조정한 방법은 같은 자료로 독립 검증할 수 없다.
