# 720p Luna Teacher와 재개 가능한 S1·S2 Student

[S15P31E109-108](https://ssafy.atlassian.net/browse/S15P31E109-108). 2026-10-20 17:40 KST까지 새 Teacher 결과를 모아 학습하고, 이후 고정 모델의 최종 벤치마크와 퇴근 전 Git 공유를 진행한다. 진행 중이며 결과와 원격 공유 여부는 `reports/`의 실제 영수증을 따른다.

Teacher는 기존 Codex 세션에서 Luna(`gpt-6-luna`)를 요청해 **실제 720p, 1fps** 프레임을 읽는다. 공급자 메타데이터가 노출되지 않아 실제 모델 신원은 `actual_model:null`, `actual_model_source:unknown`으로 기록한다. API 키나 별도 유료 API 호출은 사용하지 않는다. TEMPURA의 시간순 프레임→빈틈없는 이벤트 구간→짧은 설명 구조를 참고했다. 720p 해상도와 화면 전환 분류는 이번 실험의 선택이며 논문 설정으로 주장하지 않는다. 설명은 감사용이고 Student는 텍스트를 생성하지 않는다.

Teacher 출력은 `reviewed:false`인 AI 보조 신호다. 기존 사람 라벨의 개별 `reviewed:true` 451개 구간을 검증한 32편만 사용한다. 현재 실제 source-group 분할은 train22/validation4/test6이며 `cohort.json`을 바꾸지 않는다. Teacher는 학습 분할의 가로 영상 9편을 30초 창으로 나눈 91개 작업만 처리한다. validation/test Teacher 출력은 학습에 쓰지 않는다. 화면 전환만 있는 경계와 불확실 경계는 Student 보조 손실에서 주변 1초를 제외하고, `cooking_event`/`both`만 양성으로 쓴다. 원본 Teacher 응답과 사람 검수 상태는 수정하지 않는다.

Student는 현재·과거 특징만 받는 32채널 causal TCN과 시간순 S2 관측 정책이다. **Teacher의 720p 판독과 별개로 Student 인코더는 기존 MobileNet 224×224 처리에서 얻은 캐시를 사용한다.** 새 720p 인코더 학습이나 전체 영상 처리 지연을 측정한 실험이 아니다. 고정 threshold0.5/refractory2초, S2 기본10초 간격+경계 후2초 burst를 쓴다. 전체 영상 top-k를 쓰지 않는다. 사람 데이터 baseline과 Teacher 보조 모델은 같은 초기화/160step으로 비교하고, 후속 Teacher 묶음은 새 데이터 버전으로 보존한다. 검증상 최선과 마지막 체크포인트를 구분한다. 오늘 최종 test는 17:40 이전 실행하지 않는다. 이 영상들은 이전 개발에서 노출된 자료이므로 새 독립 일반화 평가로 해석하지 않는다.

통제 비교와 별도로 `stream_aux_v*`는 이전 모델·optimizer·scheduler·난수·순서·cursor를 계승해 새 Teacher 묶음마다40step을 추가한다. 데이터 변경은 부모/자식 hash와 바뀌지 않은 사람 특징 배열을 검증한 명시적 migration으로 남긴다. 누적 학습 예산이 달라 통제160step 결과와 별도로 보고한다. best가 이전 부모 모델에 머물 수 있어 latest의 실제 step·LR·hash·계보도 원장에 보존한다. 새 데이터도 항상 개선을 뜻하지 않는다.

`teacher_aux_v6` 이후의 새 cache importer는 Teacher 창 첫 시점도 보조 손실에서 제외한다(`core_start_excluded_v2`). Teacher가 창 경계 자체를 내부 이벤트로 출력하지 않으므로 인공적인30초절단 지점을 잘못 음성으로 가르치지 않기 위한 변경이다. 사람 손실과 기존 v1-v5 데이터는 바꾸지 않는다. 각 데이터 버전의 정책·제외 수·준비 코드 snapshot을 따른다.

## 중단과 재개

저장소 루트에서 실행한다. `config.yaml`은 JSON 문법의 YAML1.2이며, config/cohort SHA가 바뀌면 재개를 거부한다. 큐 변경 명령은 OS 잠금으로 직렬화하며 프로세스 종료 시 잠금은 해제된다.

```powershell
$p = 'experiments/boundary_detection/20261020_S15P31E109-108_luna_teacher_student/run.py'
python $p status
python $p resume
python $p prepare --max-jobs 3
python $p ingest
```

`prepare`는 원본 OID를 확인하고 720p 프레임을 원자적으로 저장한다. 완료 프레임을 재사용하며 `--max-frames 5`로 프레임 단위 중단을 시험할 수 있다. 원본이 LFS 포인터라면 해당 `video_path`만 `git lfs pull --include="경로" --exclude=`로 복원한다. Teacher 요청은 `jobs/<job_id>/request.json`, 응답은 `teacher/responses/<job_id>.json`이다. Luna를 지정한 Codex 세션에서 `teacher/prompt.txt`와 요청의 실제 이미지들을 읽어 응답을 저장한다. 단순 파일 생성만으로 판독이 수행된 것으로 기록하지 않는다. `ingest`는 JSON 스키마, 모든 입력 이미지 SHA/해상도, 요청/응답 해시, 구간 연속성과 출처를 검증한다. 완료 응답을 덮어쓰지 않는다.

`state.json`은 현재 위치, `queue.jsonl`은 불변 작업 목록, `events.jsonl`은 누적 이력이다. 원자적 replace 전 `.tmp`는 완료 산출물이 아니다. 실패 파일은 `jobs/<job_id>/failure_*.json`에 남기고 재실행하면 실패한 작업부터 재시도한다. `python $p stop`은 큐 중단 표식을 남긴다. 학생 실행은 별도의 `--stop-file`을 받으므로 [학생 실행 안내](student/README.md)와 각 run의 `status.json`을 따른다. 집에서 당일 저녁 재개할 때는 당일 마감 차단을 해제하는 **명시적 재개 절차**도 학생 안내에서 확인한다.

Student는 모델·optimizer·scheduler·Python/NumPy/torch RNG·epoch·순서·cursor·데이터/설정/코드 해시를 저장한다. 실행 중 종료돼도 마지막 완전한 체크포인트에서 이어간다. 소스와 데이터 버전을 섞지 않는다. `human_v1`과 `student.py`, 후속 보조 데이터와 해당 버전 소스를 각각 보존한다. 준비된 `data.npz`로 재개할 때 원래 Task91 특징 캐시는 필요 없다. 새 데이터 준비와 이전 실험 전체 재현에는 별도 의존 자료가 필요하다.

새 Teacher 데이터도 `student/prepare_from_cache.py`를 쓰면 준비된 `human_v1` 특징과 `portable/review_sources/`의 정확한 검수 JSON/CSV만으로 만들 수 있다. Task91의 원래 NPZ 없이도 동작하며 동일 응답 묶음의 재구성은 NPZ 전체 hash까지 일치함을 검증했다. 원래 특징 추출과 새 영상 인코더 실행까지 재현하는 경로와는 구분한다. [집에서 이어가기](reports/HOME_RESUME.md)를 따른다.

## 실제 검증

- Student 연속24step과12step 후 종료→24step 재개가 weights/optimizer/scheduler/RNG/epoch/cursor까지 bitwise 동일. train+validation26편 예측도 동일: `student/runs/resume_v1_resume_validation.json`.
- 720p 프레임5개 저장 후 중단→재개: 기존5개 SHA 불변, 그대로 재사용, 총32개 완성: `validation/frame_resume_receipt.json`.
- Teacher/Student 추가 검사와 최종 벤치마크는 완료 영수증과 원자료 경로를 남긴다. 완료 전 점수나 Git 공유를 추정하지 않는다.
