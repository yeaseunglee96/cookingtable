# 검수 구간으로 보정하거나 학습하면 고정 경계 모델보다 나아지는가

| 항목 | 내용 |
|---|---|
| 작성 · 상태 | 장효준 작업 지원 Codex · 2026-10-26 · 제한 회차 완료, 개선 미확인 · 후속 제안 대기 |
| Jira | S15P31E109-193 · 대표 Story S15P31E109-31 · Epic S15P31E109-1 |
| 질문 | 고정 모델의 사람 개발 자료 FP/FN을 줄일 수 있는가 |
| 대상 | 개인 검수 개발16편 · reviewed:true 302구간 · 286경계 · 짧은 경계126개 |
| 정답 성격 | B 개인 사람 검수 · human_reviewed_personal · 저자별 참조 유지, 팀 합의 아님 |
| 평가 층 | 시간 경계 후보 위치 · 의미 판독 정확도 미측정 |
| 판독 주체 | 고정 차분 TCN·MobileNet 확인기 및 새 차분 TCN 3857파라미터 · 비인과 오프라인 모델 |
| 매칭 · 허용 오차 | 최대 개수 일대일 ±1/3/5초 · 주 지표 ±3초 · 독립 Hungarian 검산 |
| 예산 | 기존1fps 특징 캐시16편; 보정16조건×6그룹; 학습2조건×6fold×300step, seed193 · 의미 판독 프레임0장 |
| 기준선 · 상한 | 기존 AI tune8 선택 고정 TCN/MobileNet · 인간 간 일치 상한 미측정 |
| 비교 기준 | frozen_v3 기존 결과 그대로; 모델 고정 재현과 새 human-development-fitted 회차를 구분 |
| 개발 · 평가 분할 | 기노출 개발 자료 · known URL5그룹+unknown11편 한그룹의 LOGO · 독립 최종평가 미사용 |
| 코드 · 자료 | HEAD 6fb8d4ed3d28f5dd03a6e5895f0fd7e2eefd46c1 위 미커밋 작업본 · run별 protocol/source SHA · artifact_manifest.json · 로컬 원격 미공유 |
| 모델 · 비용 | 외부 API/agy/RunPod 호출0 · 로컬 CUDA 실행 · 외부 토큰0 · 금액 미측정 |

![검수 입력부터 개선 미확인 결정까지](figures/flow.svg)

**그림 1.** 수행한 단계다. 캐시 재생성을 새 원본 디코딩 평가로 부르지 않으며 후보를 운영 승격하지 않는다.

## 요약

쉽게 말하면: 개별 검수 체크와 기존 캐시를 확인한 뒤, 고정 모델의 결과를 재현하고 보정·소형 학습을 비교했다. 기존 MobileNet의 F1 50.26%보다 보정49.62%, 학습24.23/28.09%로 낮아 개선을 확인하지 못했다. 오류·중단 계보와 전체 결과를 남기고 추가 후보 확대를 멈춘다.

## 1. 질문과 범위

조율 -198에서 사용자의 연구 재개를 전달받았다. [과거 중단 기록](../20261026_S15P31E109-193_human_dev/research_stop.json)은 그대로 두고 새 resume event를 만들었다. 입력·라벨·체크박스·기존 결과를 수정하지 않았다. 과거 AI-only 연구는 역사적 비교이며 새 학습 정답으로 읽지 않았다. 원본16편 중8편은 LFS 포인터여서 실제 바이트 검증과 디코드를 수행하지 않았다.

## 2. 정답 자료

302구간 모두 개별 `reviewed:true`를 재확인했다. manifest CSV/review/audit SHA, 저자, 시각0.0011초 일관성, 특징16개 SHA 및 평가 mask가 원본 영수증과 일치한다. unchecked/모호한 검수 구간은 이번16편에서0개다. 다른 동일 저자의 예전 export를 독립 참조로 추가하지 않았다.

공유 내부 경계286개를 사용하고 clip 처음·끝은 제외한다. 같은 문구라도 명시된 내부 경계를 유지한다. gap은 negative로 만들지 않으며 이전/현재 frame PTS 전체 support가 검수 구간 합집합에 포함될 때만 평가한다. 개발 자료의 일관성 선별16/32와 과거 노출을 보존하고 최종평가 split을 열지 않았다.

실제 영상8편은 SHA를 다시 확인했다. 다음8편은 pointer oid/size만 검증해 실영상 검증과 구분했다. 전체 OID와 원본/라벨 경로다.

| 영상 OID | LFS pointer 상태인 원본 경로 | 확인한 사람 라벨 경로 |
|---|---|---|
| sha256:4dfe8fdaf17a6682abcbec8e413ee2309c13569f12f3048f353b5ae5a2fb2a9d | video/0. 진미리/파스타_1080p_04m30s_4dfe8fdaf17a/파스타_1080p_04m30s_4dfe8fdaf17a.mp4 | Dataset/annotations/sha256-4dfe8fdaf17a/labels_진미리.json |
| sha256:6ab41cfcdba4fbfd251d889af624dda57e2c47b0ed3f4f9f996da934cd384c56 | video/0. 모진성/볶음밥_720p_03m39s_6ab41cfcdba4/볶음밥_720p_03m39s_6ab41cfcdba4.mp4 | Dataset/annotations/sha256-6ab41cfcdba4/labels_이예승.json |
| sha256:714664eea0a8de3b8686b6e2877418079753c187d104798cda96c901fe1409a7 | video/0. 박재현/전분입힌닭고기볶음_1080p_02m00s_714664eea0a8/전분입힌닭고기볶음_1080p_02m00s_714664eea0a8.mp4 | Dataset/annotations/sha256-714664eea0a8/labels_고지혁.json |
| sha256:aa528944a4a38fcd30aef139b499e7415867c296e12d70b4e9a03e21ed03e891 | video/0. 진미리/리조또_1080p_06m35s_aa528944a4a3/리조또_1080p_06m35s_aa528944a4a3.mp4 | Dataset/annotations/sha256-aa528944a4a3/labels_진미리.json |
| sha256:ca2f567d41c97157156c29b73a80e6cfca6e22c19fbb15a7d051ac76b56fc144 | video/0. 진미리/리조또_1080p_07m10s_ca2f567d41c9/리조또_1080p_07m10s_ca2f567d41c9.mp4 | Dataset/annotations/sha256-ca2f567d41c9/labels_진미리.json |
| sha256:cb17d57078199556b42d54997651baf5c552dbcb3128ee2725cc48ec12653cf3 | video/0. 모진성/볶음밥_720p_03m25s_cb17d5707819/볶음밥_720p_03m25s_cb17d5707819.mp4 | Dataset/annotations/sha256-cb17d5707819/labels_이예승.json |
| sha256:e278c5b572428bc325fed2231cf7f8faa7dedf3d450113aa5808789ee6f02cc2 | video/0. 진미리/불고기_1080p_04m12s_e278c5b57242/불고기_1080p_04m12s_e278c5b57242.mp4 | Dataset/annotations/sha256-e278c5b57242/labels_진미리.json |
| sha256:e65db103d9c68fe26cfdf4455432ee160ce279153f1b209bbbd9718ee661a2fe | video/0. 장효준/필라프_3_1080p_03m51s_e65db103d9c6/필라프_3_1080p_03m51s_e65db103d9c6.mp4 | Dataset/annotations/sha256-e65db103d9c6/labels_이예승.json |

## 3. 방법과 비교 대상

| 방법 | 바꾼 것 | 선택 자료 |
|---|---|---|
| 고정 TCN/MobileNet | 없음 · 기존 score/경계 재현 | 과거 AI tune8 상태 유지 |
| 보정 LOGO | 두 score군×threshold4×NMS2/3초=16조건 | outer 그룹을 뺀 나머지 fit에서 in-sample F1 선택 |
| 새 TCN σ1/1.5 | 검수 경계 soft target 폭만 다른 두 head | outer 제외 fit만 학습·정규화·positive weight·threshold/NMS 선택 |

FP333/280 중 낮은 prominence FP는4/0개라 prominence 필터를 기각했다. FN96개 중 threshold 없는 peak도 없는 경우는 TCN7/MobileNet11개다. 이는 수치상 실패 분해이며 영상의 행동 원인을 사람처럼 판독한 결과가 아니다.

새 TCN은 차분92차원, 폭16, dilation1/2/4, 3857파라미터. seed193, FP32, AdamW lr0.001/weight_decay0.001, gradient clip5, 300step 고정이며 early stop은 없다. 학습은 검수 mask만 사용한다. fit 정규화와 soft positive mass 기반 가중치 cap8을 적용한다. threshold7×NMS2/3초의 선택도 fit in-sample이다. 탐색 P≥0.6/R≥0.4 조건을 우선하고 충족 시 F1, 미충족 시 precision×min(1,R/0.4), recall, 짧은 NMS, 높은 threshold로 정한다. 운영 승인 기준이 아니다.

## 4. 측정 방법

알려진 URL5개는 각각 한 그룹, 출처 미상11편은 보수적으로 한 그룹에 묶었다. outer 그룹은 학습과 파라미터 선택에서 제외하고 예측만 모았다. 표의 micro는 전체 held 예측의 TP/FP/FN을 합친 값이다. 그룹 macro는 각 그룹 F1의 산술평균이며11편 그룹과1편 그룹을 같은 비중으로 세므로 micro와 의미가 다르다. 출처 미상끼리 묶어도 진짜 독립성을 증명하지 못하며 known/unknown 간 미확인 중복 가능성이 남는다.

정답286개의 FN 분모를 유지했다. 짧은 구간3초 이하에 닿는 참조126개도 같은 매칭으로 누락을 센다. FP/분은 eligible1fps sample 수/60으로 나눈다. decode·encoder·IO·startup을 제외한 캐시 head 계산과 전체 파이프라인 속도를 구분했다.

## 5. 결과

| 방법 | P (%) | R (%) | F1 (%) | TP/FP/FN | FP/분 | 짧은 누락 (%) | 반복 수 · 범위 |
|---|---:|---:|---:|---|---:|---:|---|
| 고정 차분 TCN | 36.33 | 66.43 | 46.97 | 190/333/96 | 4.542 | 42.86 | 1회 · 고정 재현 |
| 고정 MobileNet 확인기 | 40.43 | 66.43 | 50.26 | 190/280/96 | 3.819 | 47.62 | 1회 · 고정 재현 |
| threshold/NMS 보정 LOGO | 38.67 | 69.23 | 49.62 | 198/314/88 | 4.283 | 42.86 | 6개 그룹 · 16조건 |
| 학습 TCN σ1.0 | 37.78 | 17.83 | 24.23 | 51/84/235 | 1.146 | 84.13 | 6개 그룹 · seed193 1개 |
| 학습 TCN σ1.5 | 35.87 | 23.08 | 28.09 | 66/118/220 | 1.609 | 76.98 | 6개 그룹 · seed193 1개 |

고정 TCN의 새 GPU 경계는16/16편 기존 출력과 일치했다. score 최대 절대차3.5762786865234375e-7로 bit-exact는 아니다. 단순 CUDA smoke, 실제 Conv1d 실행, 전체16편 frozen head 재생성 검증을 구분했다. MobileNet encoder/checkpoint를 새로 실행한 것은 아니며 기존 mobile score 캐시를 재평가했다.

| 방법 | 허용 오차 | P/R/F1 (%) | 반복 수 · 범위 |
|---|---|---|---|
| 고정 TCN | ±1초 | 23.33/42.66/30.16 | 1회 · 개발16/286경계 |
| 고정 TCN | ±3초 | 36.33/66.43/46.97 | 1회 · 개발16/286경계 |
| 고정 TCN | ±5초 | 42.45/77.62/54.88 | 1회 · 개발16/286경계 |
| 고정 MobileNet | ±1초 | 25.74/42.31/32.01 | 1회 · 개발16/286경계 |
| 고정 MobileNet | ±3초 | 40.43/66.43/50.26 | 1회 · 개발16/286경계 |
| 고정 MobileNet | ±5초 | 46.17/75.87/57.41 | 1회 · 개발16/286경계 |
| 보정 LOGO | ±1초 | 24.41/43.71/31.33 | 1회 · 개발16/286경계 |
| 보정 LOGO | ±3초 | 38.67/69.23/49.62 | 1회 · 개발16/286경계 |
| 보정 LOGO | ±5초 | 44.53/79.72/57.14 | 1회 · 개발16/286경계 |
| 학습 σ1.0 | ±1초 | 23.70/11.19/15.20 | 1회 · 개발16/286경계 |
| 학습 σ1.0 | ±3초 | 37.78/17.83/24.23 | 1회 · 개발16/286경계 |
| 학습 σ1.0 | ±5초 | 43.70/20.63/28.03 | 1회 · 개발16/286경계 |
| 학습 σ1.5 | ±1초 | 22.83/14.69/17.87 | 1회 · 개발16/286경계 |
| 학습 σ1.5 | ±3초 | 35.87/23.08/28.09 | 1회 · 개발16/286경계 |
| 학습 σ1.5 | ±5초 | 42.39/27.27/33.19 | 1회 · 개발16/286경계 |

| 방법 | 그룹 macro F1 (%) | 그룹 F1 범위 (%) | 반복 수 · 범위 |
|---|---:|---:|---|
| 학습 σ1.0 | 32.68 | 0.00–47.06 | 6개 그룹 · 동일 seed 1개 |
| 학습 σ1.5 | 36.27 | 22.22–55.17 | 6개 그룹 · 동일 seed 1개 |

fold별 학습/held 규모·선택·예측수는 다음과 같다. soft target≥0.5 sample 비율은 학습 class 분포의 요약이며 정확한 soft mass/eligible 수/positive weight는 [fold_summary.json](fold_summary.json)에 있다. fold00은 출처 미상11편을 held로 두므로 fit5편·55경계만 남는다.

| 조건/fold | fit/held 편 | fit/held 초 | fit/held 경계 | fit positive 비율 | threshold/NMS초 | fit/held F1 (%) | held 예측수 |
|---|---:|---:|---:|---:|---|---|---:|
| sigma1.0/fold00 | 5/11 | 867.0/3542.3 | 55/231 | 15.0% | 0.75/2.0 | 87.6/19.9 | 90 |
| sigma1.0/fold01 | 15/1 | 4302.3/107.0 | 267/19 | 15.2% | 0.65/2.0 | 71.0/38.5 | 7 |
| sigma1.0/fold02 | 15/1 | 4204.3/205.0 | 277/9 | 15.9% | 0.55/3.0 | 68.5/46.2 | 17 |
| sigma1.0/fold03 | 15/1 | 4190.3/219.0 | 275/11 | 15.8% | 0.65/3.0 | 69.8/44.4 | 7 |
| sigma1.0/fold04 | 15/1 | 4289.3/120.0 | 282/4 | 15.9% | 0.65/3.0 | 69.6/47.1 | 13 |
| sigma1.0/fold05 | 15/1 | 4193.3/216.0 | 274/12 | 15.8% | 0.65/2.0 | 70.1/0.0 | 1 |
| sigma1.5/fold00 | 5/11 | 867.0/3542.3 | 55/231 | 18.2% | 0.75/2.0 | 85.4/24.5 | 120 |
| sigma1.5/fold01 | 15/1 | 4302.3/107.0 | 267/19 | 19.0% | 0.65/2.0 | 68.7/55.2 | 10 |
| sigma1.5/fold02 | 15/1 | 4204.3/205.0 | 277/9 | 19.6% | 0.55/3.0 | 67.1/52.2 | 14 |
| sigma1.5/fold03 | 15/1 | 4190.3/219.0 | 275/11 | 19.6% | 0.65/2.0 | 66.9/40.0 | 4 |
| sigma1.5/fold04 | 15/1 | 4289.3/120.0 | 282/4 | 19.6% | 0.65/2.0 | 68.2/23.5 | 30 |
| sigma1.5/fold05 | 15/1 | 4193.3/216.0 | 274/12 | 19.6% | 0.55/3.0 | 67.6/22.2 | 6 |

12fold 학습시간 합계 16.560초, torch 최대 allocated 18.17MiB. 이는 optimizer loop만 포함하며 모델 로드·fit threshold 선택·파일 저장을 제외한다. 실제 local RTX4050 Laptop6GB/torch2.7.1+cu128/CUDA12.8, FP32/TF32 disabled이며 과거5060 속도와 동등 비교하지 않았다. 전체 영상 RTF와 서비스 SLA는 미측정이다. 현재 GPU에 다른 desktop 프로세스가 있었고 배경 부하를 통제하지 않았다.

## 6. 무엇을 놓쳤나

| 사례 | 원인 분류 | 실제 관측과 한계 |
|---|---|---|
| 학습 fit점수와 held 격차 | 기타 | fold00 fit F1 87.62/85.44% 대 held19.94/24.50%; fit5편 규모·그룹 불균형·분포 차이·in-sample 선택 과적합 가설. 인코더나 구조 원인으로 확정하지 않음 |
| 낮은 FP와 큰 FN | 신호 무반응 | 학습 후보 FN235/220, 단순 FP 감소를 개선으로 표시하지 않음 |
| diagnostic_v1 | 기타 | 미복원 영상 pointer를 actual media SHA와 비교해 중단; failure/protocol/source 보존 |
| diagnostic_v2 | 기타 | ai_env CUDA smoke 통과 뒤 cuDNN native 로딩 오류 exit1; Python 예외 없음. 외부 사후 receipt 보존 |
| calibration_v1 | 기타 | nms_s 인자 연결 오류로 지표 생성 전 실패; source 보존, 수정한 calibration_v2 연결 |
| progress RUNNING 잔여 | 기타 | 마지막fold heartbeat는 RUNNING, completion/process exit0가 terminal 근거. summary에 별도 정정, 원본 heartbeat 보존 |

## 7. 다음 단계에 주는 것

현재 결론은 **개선 미확인·신규 후보 승격 보류**다. 조건 확대를 자동 반복하지 않는다. 다음 가설은 fit 규모를 늘리기 전에 동일 원본/촬영 그룹의 실제 출처를 정리하고, fit 내부 threshold 선택을 분리했을 때 과적합이 얼마나 줄어드는지 진단하는 것이다. 독립 최종평가를 사용해 선택하지 않는다. 별도의 사용자/조율 작업 범위가 정해지면 새 회차로 진행한다.

Spring -194에는 resume→입력 실패→native exit→환경 변경 새run→완료, 보정 실패/수정, 학습 fold checkpoint와 stale progress/terminal 구분을 전달했다. event는 원본 artifact/hash를 가리킨다. 모델 학습 checkpoint는 완료 fold 증거이며 RNG/dataloader 포함 재개 호환성·프로세스 crash 복구는 검증하지 않았다. 이번 실행은 restart-only다.

## 8. 한계

일관성 선별·기노출 개발16편이며 팀 합의 정답이나 독립 최종 성능이 아니다. 모델은 미래 문맥을 사용하는 비인과 오프라인 TCN이라 실시간 모델로 표시하지 않는다.1fps 해상도·정답 문구의 내부 경계 정의·작은 fit·미상 출처를 함께 고려해야 한다. 두 후보 각각 seed1개로 seed 분산을 측정하지 않았다. 데이터로 고른 방법군을 같은 개발 자료에서 살펴본 추가 노출도 있으므로 LOGO만으로 무편향 최종평가라고 주장하지 않는다.

원본8편은 포인터뿐이고 feature extraction을 재실행하지 않았다. 기존 생성 receipt와 OID/해시 연결은 확인했으나 포인터 상태 영상의 실제 바이트를 새로 검증한 것은 아니다. MobileNet GPU 재추론, 전체 디코딩/모델 pipeline, 완전 재개, 운영배포, 비용 청구 검증은 미실행이다. 커밋/push/MR도 없다.

## 9. 재현

로컬 가용 환경은 `C:/Users/SSAFY/miniforge3/envs/computer_vision/python.exe`다. 다른 PC에서는 snapshot의 버전·device를 확인한다. 설치를 강요하거나 전역 환경을 바꾸지 않는다. 아래 `<새ID>`는 실행 시 아직 없는 ID로 바꾼다. 같은 run 디렉터리는 거절한다.

```powershell
python launch.py --python C:/Users/SSAFY/miniforge3/envs/computer_vision/python.exe --phase diagnose --run 새진단ID
python launch.py --python C:/Users/SSAFY/miniforge3/envs/computer_vision/python.exe --phase compare --run 새보정ID --parent diagnostic_v3
python launch.py --python C:/Users/SSAFY/miniforge3/envs/computer_vision/python.exe --phase train --run 새학습ID --parent calibration_v2
python verify.py
```

실행당 run.py와 사용한 역사적 pure 함수 source를 복사하고 training_protocol은 train_heads.py SHA를 고정한다. [artifact_manifest.json](artifact_manifest.json)에 checkpoint12개/score12개 및 protocol/receipt 해시가 있다. [verification.json](verification.json)은 독립 Hungarian으로5결과군×3허용오차의 per-video TP/FP/FN을 검산하고12fold의 fit/held group 분리·checkpoint/score SHA를 검사해 PASS했다. fresh checkpoint 재추론·재개 검증을 뜻하지 않는다.

## 10. 정정 이력

| 날짜 | 변경 | 이유·영향 |
|---|---|---|
| 2026-10-26 | 새 resume event와 전용 폴더 | 과거 paused 원본 유지, 새 실행과 연결 |
| 2026-10-26 | 기본 CPU torch 관측→기존 CUDA 환경 확인 | 초기 관측은 사실로 보존; 실제 선택환경을 별도 기록 |
| 2026-10-26 | actual media/pointer 검증 분리 | 캐시 범위로 제한; 원본 decode 검증 주장 없음 |
| 2026-10-26 | ai_env native 종료→computer_vision 재시도 | 환경 변경, 실패원문/소스 보존; 성공run만 덮어쓰기 금지 |
| 2026-10-26 | calibration 인자 수정 후 v2 | 실패run·diff 및 새 protocol/source 보존 |
| 2026-10-26 | stale progress를 terminal 근거로 정정 | 원본 RUNNING heartbeat 삭제 없이 summary에 기록 |
