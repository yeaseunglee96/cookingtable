# S1 attention 전이 검출과 TCN·KTS 곡선 재학습

2026-10-23 전체 추출·176개 head 학습·평가·수치 검증을 완료했다. [완료 보고서](runs/attention_v1/report.html)를 기준으로 읽는다. 후속 [신호별 시간 패턴 학습 비교](../20261023_signal_shape_fusion/README.md)는 별도 실험으로 보존했다. 사용자가 master 커밋·push를 요청하여 코드·결과·그림·재현용 특징과 head 가중치를 공유 대상으로 준비했다. 아래의 로컬 미공유 표현은 최초 실행 당시 기록이며 실제 게시 상태는 원격 Git 커밋으로 확인한다. 인코더 대형 가중치·실행환경 runtime은 공유 대상에서 제외한다.

사용자가 2026-10-23 요청한 로컬 탐색 실험이다. Jira 키는 미발급이며 기존 완료 Task를 이번 작업으로 재사용하지 않는다. Git 커밋·push·Jira 게시를 수행하지 않았다. 현재 상태는 [진행 화면](execution/progress.html), [실행 상태](execution/status.json), 실행별 completion.json에서 확인한다. 실패·미완료를 성공으로 해석하지 않는다.

## 질문과 비교

최종 임베딩 대신 인코더 내부 attention의 관계와 시간 변화를 사용하면 S1 경계 검출이 개선되는가? 영상마다 팬 위치와 움직임이 다른 상황에서 일반화되는지는 성능으로 확인하며, attention 자체가 위치 불변이라고 가정하지 않는다.

두 고정 인코더는 `google/embeddinggemma-2`와 `revliter/internvideo_next_large_p14_res224_f16`이다. revision·정밀도·실제 사용 장치와 가중치 해시는 [계획](protocol.json), 각 `*-download.json`, `*-encoder-validation.json`에 기록한다. 사용자가 이 두 인코더와 TCN·KTS 실험을 명시적으로 선택했다. 새 생성형 라벨링이나 유료 API 호출은 없다.

각 인코더에서 기존 임베딩, attention 관계 그래프, 집중도·엔트로피 요약, 임베딩+attention 결합을 비교한다. Gemma는 vision 4·8·16번째 층, InternVideo는 backbone 8·16·24번째 층을 사용한다. 4×4 공간 위치의 16개 query와 모든 유효 key 사이의 실제 softmax attention을 추출하고 key를 공간 격자로 합친다. InternVideo는 4초·16프레임의 시간축도 4구간으로 합친다. 전체 attention 행렬·물체 정답·인과적 중요도는 아니다. Gemma 텍스트 층과 InternVideo의 clip_projector attention pooling은 이번 비교 대상이 아니다.

후반 비교는 TCN 단독, KTS 곡선, KTS 전역 DP, TCN 곡선 재학습, KTS 곡선 재학습, 같은 시점 결합, 전후 곡선 결합, 차분 TCN까지 더한 7채널 결합이다. 그림의 픽셀이 아닌 원래 수치를 학습한다. [기존 AI50 실험](../20261022_S15P31E109-134_ai50_best_embedding_signals/README.md)의 설정·분할·원본별 OOF를 유지한다. 공통 차분 분기는 해당 과거 Run의 검증된 OOF 곡선을 재사용하며 새로 학습했다고 세지 않는다.

## 입력·평가와 근거의 범위

AI50 50원본·65클립, 21,268개 관측 시각을 사용한다. 원본 기준 훈련30/검증16/개발 테스트4와 외부 수집 그룹 비중첩을 유지한다. 기존 32편은 훈련·정규화·평가에서 제외한다. TRAIN 내부는 원본별 4fold OOF이며 하나뿐인 수집 그룹을 나눈 독립 수집 그룹 OOF가 아니다. 같은 원본의 다른 클립도 held fold의 fitting·정규화·checkpoint 선택에서 제외한다.

참조는 **미검수 AI 라벨**이며 reviewed:false를 유지한다. 과거에 노출된 개발 테스트 4원본은 독립 최종 평가가 아니다. 주지표는 검증 선택 임계값·2초 NMS의 micro boundary F1 ±1초, 보조는 ±3초와 분당4후보다. 모든 표현·방법의 검증 선택을 먼저 고정하고 이후 새 개발 테스트 head 추론을 수행한다. 고정 예산 KTS DP는 별도로 기록한다.

첫 TCN과 meta head는 seed104/205, 각400 updates, width32, dilation1/2/4를 사용한다. 8개 인코더·표현 조합에서 새 head 176개·70,400 updates를 계획한다. 실제 실행 수는 Run completion.json을 따른다. 인코더 가중치를 학습하지 않는다. 원래 임베딩도 대조군으로 함께 산출하므로 attention만 사용하면 연산이 줄어든다고 주장하지 않는다.

Gemma는 원래 해상도 전체 프레임, InternVideo는 224 중앙 crop과 4fps·4초 창을 쓴다. 모델 간 차이에는 전처리·시간 범위 차이도 포함된다. 입력 곡선 기준 meta 문맥은 ±7초이며 인코더·1차 TCN·KTS를 포함한 전체 문맥은 더 크고 비인과적이다.

## 실행과 산출물

공통 설정은 [config.yaml](config.yaml), 주 실행 진입점은 [run.py](run.py)다. 새 Run 이름을 사용하고 과거 결과를 덮어쓰지 않는다. 이 PC의 준비된 실행 환경은 `runtime/venv/Scripts/python.exe`이며 runtime 가중치·패키지는 Git에서 제외한다.

```powershell
& runtime/venv/Scripts/python.exe run.py --run attention_v1
```

기존 추출 프로세스를 이어받는 경우 `--wait-gemma-pid <확인한 PID>`를 지정한다. 실행 중인 동일 작업을 중복 실행하지 않는다. `execution/active.lock`과 status.json의 PID·명령을 먼저 확인한다. 전원 절전을 작업 중에만 억제하고 끝나면 해제한다. axMap 선점은 실제 실행 세션에서 확보하고 작업 종료 시 반납한다.

- `features/<encoder>/`: 실제 시각별 임베딩·attention graph·요약과 클립별 해시·시간 기록.
- `runs/attention_v1/`: source snapshot, 입력·설정·환경, OOF 감사, checkpoint, 검증 선택 동결, 평가 결과, 독립 알고리즘 수치 검사, CPU/GPU 추론 재현.
- `runs/attention_v1/report.html`: 검증·보고서 생성이 끝난 뒤 생기는 최종 보고서. 실제 완료 전에는 존재하지 않는다.
- `execution/`: 진행 상태·단계별 stdout/stderr와 실패 기록.
- [미리보기](preview/attention_comparison.png) · [시간 변화 예시](preview/attention_trajectory.png): TRAIN 한 영상의 설명용 자료이며 성능 결과가 아니다.

단일 처리에서 묶음 처리로 바꾸기 전 코드는 `source_single_v1/`에 보존했다. 각 클립은 실제 사용한 두 source SHA를 기록한다. 인코더 출력 불변성, 실제 attention 수치 재계산, 전체 batch 행 정렬, InternVideo 원래 naive 경로와 SDPA 결과를 검증했다. 수치 검사는 같은 에이전트가 수행한 별도 계산이며 독립 사람 검토가 아니다. 최종 검증 상태는 `verification.json`으로 판단한다.
