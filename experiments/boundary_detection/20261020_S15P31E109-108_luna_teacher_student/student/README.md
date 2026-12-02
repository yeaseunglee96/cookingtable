# 재개 가능한 causal S1·S2 Student

[최종 벤치마크](../reports/final_benchmark.md) · [집에서 재개하기](../reports/HOME_RESUME.md) · [최종 독립 패키지](exports/portable_final_v1/)

오늘 학습은 실제17:39:00에 중단했다.17:39:43에 평가할 체크포인트4개를 고정한 뒤17:40 이후 test6편을 평가했다. test 결과로 모델을 다시 선택하지 않았다. Teacher37개 창을 검증했고 학습에는36개 창/1,033개 보조 샘플을 사용했다. 미사용 응답1개와 미처리54개 창은 다음 세션에 보존했다.

## 모델과 학습

32편의 개별 사람 `reviewed:true` 451구간을 확인하고 source-group 기준 train22/validation4/test6으로 고정했다. 기존 MobileNet576차원 벡터를1fps로 맞춘 뒤 `e(t)`와 `abs(e(t)-e(t-1))`를32채널 causal TCN에 넣는다. 미래 특징을 쓰지 않는다. 정규화는 사람 검수된 train 샘플만 사용한다.

Teacher 판독은 실제720p이며 Student는 기존224×224 인코더 처리의 캐시를 사용한다. 새 인코더 실행이나 전체 영상 지연을 측정한 실험은 아니다. Student는 설명 문장을 생성하지 않는다. Teacher는 Luna를 요청했지만 실제 모델 신원이 미노출이라 null/unknown으로 남겼다. 별도 유료 API 호출은 하지 않았다.

AI 보조 신호는 `reviewed:false`로 보존하며 사람 정답으로 승격하지 않는다. 검증된 train Teacher 응답과 기존 사람 검수 시간의 교집합에만 보조 손실을 준다. `cooking_event`/`both`만 양성이고 shot-change-only/uncertain 주변±1초는 제외한다. v6 이후 새 데이터는 인공30초절단을 음성으로 잘못 가르치지 않도록 창 첫 시점도 제외한다(`core_start_excluded_v2`). 사람 손실과 기존v1-v5 데이터는 변경하지 않았다.

- `human_baseline_v1`: 사람 정답으로160step 학습했고 validation best는120step이다.
- `teacher_aux_v1`~`teacher_aux_v9`: 같은 초기화와160step으로 새 보조 데이터 버전9개를 비교했다. 사람 validation weighted BCE로 고른 모델은6개 Teacher 창을 사용한 `teacher_aux_v2`, best160step이다.
- `stream_aux_v1`~`stream_aux_v6`: 모델·optimizer·scheduler·RNG·epoch·순서·cursor를 계승하고 새 데이터마다40step을 추가했다. 실제 누적160→200→240→280→320→360→400step을 학습했다. 누적 예산이 달라 통제 비교와 구분한다.

연속 학습 best는 부모160step 가중치를 유지했고 latest는400step이다. 최신 가중치가 실제로 바뀌었고 optimizer step도400임을 확인했다. 각 best/last hash·실제 step·LR·계보·데이터 정책은 `model_selection.json`에 있다.

## 최종 평가

Test6편/46개 내부 경계의 합산 micro F1이다. 관측 프레임 수가 서로 달라 동일 예산 비교가 아니다.

| 사전 고정 모델 | F1±1초 | F1±3초 | F1±5초 | S2 A 포착 | 선택/전체 프레임 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 사람 기준 best120 | 0.3038 | 0.3924 | 0.4177 | 21/46 | 413/1510 |
| 선택 Teacher 보조 best160 | 0.3312 | 0.4076 | 0.4204 | 22/46 | 411/1510 |
| 연속 학습 best160 | 0.3312 | 0.4076 | 0.4204 | 22/46 | 411/1510 |
| 최신 연속 학습400, 보조 비교 | 0.4124 | 0.4948 | 0.4948 | 17/46 | 286/1510 |

최신 모델은 F1이 높지만 A 포착 수와 선택 프레임 수가 감소했다. S1 정확도와 S2 관측 기회를 함께 판단해야 한다. 이 자료는 이전 개발에 노출됐으며 새 독립 일반화 검증으로 해석하지 않는다. 이전 Task105의 전영상 top-k/그룹 OOF와도 조건이 다르다.

S1은 threshold0.5/refractory2초, S2는 기본10초 관측+검출 후2초간1fps burst다. 전영상 top-k를 쓰지 않는다. 원자료는 `runs/<run>/eval_*_test/`, 정책 비교는 `policy_comparisons/`, 평가 영수증은 `final_evaluation/receipt.json`이다. 독립 Hungarian72조건/12합산과 S2 재실행도 일치했다.

## 중단과 재개

체크포인트는 임시 파일을 flush/fsync한 뒤 원자적으로 게시한다. 모델·optimizer·scheduler·Python/NumPy/torch RNG·epoch·step·순서·cursor와 데이터/설정/코드 hash를 저장한다. `pointers.json`이 best/last를 구분하며 hash가 다르면 재개를 거부한다. `fork_dataset.py`는 불변 사람 배열과 부모 hash를 확인하고 새 데이터 migration을 별도 계보로 남긴다.

기존 frozen 코드를 바꾸지 않고 `run_student.py`가 해당 데이터 버전의 원래 소스를 불러온다. 각 run의 `status.json`에 재개 명령이 있다. 연구실 cutoff 이후 당일 저녁 이어가려면 별도 `resume_home.py`로 새 실행과 실제 종료시각을 명시한다. 시계를 바꾸지 않는다.

최종 패키지 `exports/portable_final_v1`은 baseline/선택 aux/latest stream의 best·last, 준비 데이터, 원래 코드, 환경, matcher, 검수 보관본, Teacher 출처와 재개 도구를 포함한다.124,000,774bytes/346개 입력의 모든 hash를 확인했다. 해당 폴더에서:

```powershell
python resume_home.py --student-root student --context-root . --from-run stream_aux_v6 --run home_continuation_v1 --max-steps 560 --until "2026-10-21T02:00:00+09:00"
```

원래 Task91 NPZ 없이 준비된 사람 특징과 정확한 검수 JSON32개/CSV32개만으로 새 Teacher 데이터도 만들 수 있다. 저장소 루트의 학생 도구 `prepare_from_cache.py --dataset 새로운_이름 --archive-only`를 쓰며 기존 버전을 덮어쓰지 않는다. 같은36개 응답의 재구성은 NPZ 전체 byte/SHA까지 일치했다.

`continuous_status.json`은 큐 상태, `continuous_events.jsonl`은 누적 이력, `continuous_logs/`는 각 호출·실패 기록이다. `signals/STOP_CONTINUOUS`가 있으면 다음 step 전에 저장하고 중단한다. 새 세션에서 명시적으로 신호를 해제하고 새 실제 종료시각을 지정한다. [집 재개 안내](../reports/HOME_RESUME.md)에 전체 명령이 있다.

## 실제 재개 검증

- 연속24step과12step 후 총24step까지 재개한 weights/optimizer/scheduler/RNG/epoch/cursor가 bitwise 동일했고 train+validation26편 예측도 같았다: `runs/resume_v1_resume_validation.json`.
- 실제 마감 후17:40:57에160→161step이 수행됐고 원래 수치 경로의11개 핵심 상태가 같았다: `home_after_cutoff_validation.json`.
- 최종 패키지 별도 복사본에서 실제17:43:33에400→401step/optimizer401과 원래91 캐시 없는36개 Teacher 데이터 재구성 byte 일치를 확인했다: `portable_final_v1_validation.json`.
- 원격 Git/LFS 재다운로드와 최신 모델 복구는 `../validation/remote_portable_final_v1.json`을 따른다. 집PC 자체 환경은 아직 실행하지 않았다.

문서 UTF8 교정 전 깨진 문자열은 `../validation/student_readme_encoding_before.txt`와 교정 기록에 보존했다. 모델·원본 데이터·원래 코드·동결 패키지·선택 원장은 문서 교정 때문에 변경하지 않았다.
