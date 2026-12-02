## 문제와 범위

Jira [S15P31E109-777](https://ssafy.atlassian.net/browse/S15P31E109-777). 마디 4-27의 학습 27B는 잠금 59클립에서 Sonnet 이름 일치 0.604로 기존 절반 모델 0.664보다 낮았다. 같은 크기의 **어댑터 없는 Qwen3.5-27B**를 같은 59클립·지시문·vLLM 설정으로 재어 어댑터 관련 하락 여부를 진단한다. 서빙·배포는 포함하지 않는다.

## 실행 전 기준과 전후 실측

- 실행 전 Jira·`PREREG.md` 커밋 `42913f2247`에 고정: 59개 완주, 동일 11,004 Sonnet 재료 이름 초 분모. 기본−학습 차이 ≥0.020과 클립 단위 쌍체 부트스트랩 95% 구간의 하한 >0이면 어댑터 관련 하락 신호.
- 실제 4-22 학습 65클립·13채널 대 잠금 59클립·12채널의 공유 채널·클립은 각각 0.
- 기본 27B **6,229/11,004=0.566**, 학습 27B **6,644/11,004=0.604**. 기본−학습 **−0.0377**, 95% 구간 [−0.125, 0.041]. 사전 하락 신호 기준 미달; 학습 모델 개선도 구간이 0을 걸쳐 확정하지 않는다.
- 2차 진단: 4-27에서 확인한 표기 `nori/seaweed`·`scallion/green onion`을 양쪽에 동일 적용하면 0.607 대 0.674. 재료 칸 빈 초는 기본 435/11,004(3.95%), 학습 826/11,004(7.51%). 원래 판정을 대체하지 않는다.
- Runpod A100 80GB PCIe 약 31.9분, 표시 가격 기준 약 $1.11(실청구 미조회), 새 유료 모델 API 없음. 포드 DONE·read_rc_0 뒤 삭제. 원답 59개·3,576행을 보존했다.

```mermaid
flowchart LR
  A[4-20 잠금 59클립·Sonnet 답] --> C[동일 read_locked.py]
  B[어댑터 없는 Qwen3.5-27B] --> C
  C --> D[기본 모델 59개 원답]
  E[4-27 학습 모델 59개 원답] --> F[score.py + 4-20 agree.py]
  D --> F
  A --> F
  F --> G[agreement.json: 기본−학습 −0.0377]
  D --> H[sensitivity.py: 표기·공백]
  E --> H
```

## 파일·함수 읽기 순서

1. `PREREG.md`: 질문·고정 입력·신호 기준·시간/비용 한도.
2. `check_overlap.py`·`overlap_4_22.json`: 실제 4-22 학습 manifest와 잠금 채널·클립 중복 검사.
3. `pod/start.sh`·`launch.py`: 원본 27B 로딩, 동일 판독 설정, watchdog·자가 삭제.
4. `fetch.py`: 원본 답·로그의 볼륨→작업 트리 읽기 전용 복사.
5. `score.py`의 `main()`·`agreement.json`: 원래 4-20 채점과 사전 비교, 4-27 점수 재현 검증.
6. `sensitivity.py`·`sensitivity.json`, `results.md`: 별도 표기/빈칸 진단, 해석·한계.
7. `runs/20261113_run1/{manifest.json,teacher/,trained_776/,out/locked/,logs/}`: 입력·두 모델 원답·사용량·시간 근거. 저장소 규칙으로 제외되는 `.log` 전문은 Runpod 볼륨 `s15p31e109-777-27b-base/logs/`에 있다.

## 검증과 한계

`python check_overlap.py`, 실험 폴더에서 `python score.py --manifest runs/20261113_run1/manifest.json --teacher runs/20261113_run1/teacher --base runs/20261113_run1/out/locked --trained runs/20261113_run1/trained_776`, 같은 인수의 `python sensitivity.py`를 재실행했다. 59/59 결과, 두 모델 누락·실패 0, 학습 27B의 기존 6,644/11,004와 잠금 분모 11,004를 검증하고 `git diff --check`를 통과했다. 이 실험은 4-27 결과를 본 뒤 같은 잠금 자료에서 정한 후속 진단이다. Sonnet 일치는 사람 정답 정확도가 아니며, 독립 검증으로 재사용하지 않는다. 1인칭은 별도 사람 라벨 충돌 검수가 필요하다.
