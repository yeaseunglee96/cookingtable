# 마디 4-29: 단일 L40에서 유휴 학습과 요청 서빙 전환

- Jira: [S15P31E109-793](https://ssafy.atlassian.net/browse/S15P31E109-793)
- 검토: [Draft MR !613](https://lab.ssafy.com/s15-final/S15P31E109/-/merge_requests/613), 대상 `master`.
- 부모: 가지 4의 서빙 마디 4-23. 앱 연결 작업 [S15P31E109-783](https://ssafy.atlassian.net/browse/S15P31E109-783)과 별도 작업 트리에서 진행한다.
- 질문: 한 Pod에서 사용자의 27B 판독을 지키면서 요청이 없는 시간만 학습에 쓸 수 있는가?
- 현재 판정: **구현 중, 운영 미적용.** 기존 서빙에는 자동 학습 중단이 없었고, 기존 27B LoRA 학습은 최대 64GB를 사용했다.

## 사전에 정한 통과 조건

1. 유휴 시간에는 27B와 학습이 동시에 GPU에 올라가지 않는다. 48GB L40에서 실제 학습 최대 메모리를 측정한다.
2. 학습 중 인증된 앱 판독 요청이 들어오면 학습을 중단하고 체크포인트를 확인한 뒤 27B를 재기동한다. 이미 처리 중인 요청과 연속 요청은 유실·중복되지 않는다.
3. 저장한 체크포인트에서 모델·옵티마이저·진도를 이어 실행해 같은 작업이 중복되지 않는다.
4. 요청부터 결과까지의 추가 지연, 강제 종료 횟수, 실패 시 서빙 복귀, 비용을 기록한다. AWS 호출 제한보다 재기동이 길면 앱 작업 대기열 계약을 먼저 고친다.

## 첫 구현과 남은 검증

- `infra/runpod/27b-serving/idle_training.py`: 요청 수와 유휴 시간을 한 잠금 아래 관리하고, 학습 종료 신호→체크포인트 확인→서빙 기동 순서로 처리한다. 학습이 끝나거나 실패하면 무한 재실행하지 않는다.
- `proxy.py`는 인증·요청 크기를 통과한 POST만 GPU 요청으로 예약한다. 유휴 학습은 설정을 켜기 전에는 동작하지 않는다.
- 기존 `train27.py`는 마지막에만 어댑터를 저장한다. 종료 신호 체크포인트와 48GB 사용량이 확보되지 않아 현재 학습 명령으로 연결할 수 없다.
- 2026-11-14 13:33 KST 확인: 운영 AWS의 `READ_ENABLED=true`, `READ_MODEL=Qwen/Qwen3.5-27B-FP8`, `READ_OPENAI_EVERY=1`, `READ_BASE_URL`은 L40 Pod `951vod1cvx4yo1`의 인증 프록시를 가리켰다. 공개 `/health`는 HTTP 200이었다. 이 읽기 전용 확인은 Pod 내부 GPU 사용량이나 학습 전환 가능성을 검증하지 않는다.
- 48GB 파일럿의 입력 관문·중단 기준은 [실행 전 계획](../../../experiments/boundary_detection/20261114_S15P31E109-793_idle_qlora/PREREG.md)에 고정했다. 가지 6의 권장 123클립 중 70클립은 선생 답이 없어 바로 학습하지 않는다.
- `train_qlora_resume.py`와 `checkpoint_store.py`로 원본 27B의 NF4 4비트 LoRA 한 걸음 파일럿 후보를 준비했다. 입력·사진·설정 해시를 확인하고 완성 어댑터·옵티마이저·스케줄러·난수·다음 위치만 공개한다. GPU 없는 저장 완료·중간 실패·입력 변경 거절 시험 2개가 통과했다. **실제 27B 로드와 L40 메모리·중단 시간은 아직 시험하지 않았다.**
- Windows 시험은 3개 통과, POSIX 신호 시험 1개를 건너뛰었다. 격리 Linux 컨테이너에서는 4개 모두 통과해 대기 요청 우선 처리와 모의 학습 프로세스의 종료 신호→체크포인트 기록→모의 모델 재기동을 확인했다. 실제 L40 자원·복귀 지연, 앱 타임아웃은 미검증이다.

## 이어받기

`python -m unittest -v test_proxy.py test_idle_training.py`를 `infra/runpod/27b-serving`에서, `python -m unittest -v test_checkpoint_store.py`를 `experiments/boundary_detection/20261114_S15P31E109-793_idle_qlora`에서 실행한다. 다음에는 기존 L40의 서빙 요청이 없는 구간을 확인하고, 원본 27B·자료의 디스크 적합성 뒤 4비트 한 걸음과 Linux 신호 시험을 수행한다. 그 결과를 확인하기 전에는 운영 Pod에 자동 학습을 켜지 않는다.
