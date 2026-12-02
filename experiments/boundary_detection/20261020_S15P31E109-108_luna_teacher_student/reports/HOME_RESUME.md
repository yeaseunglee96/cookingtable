# 집에서 이어서 작업하기

작업 브랜치는 `work/S15P31E109-108-20261020`이다. 최종 공유 커밋과 검증 상태는 이 폴더의 `git_final_receipt.json`을 따른다. 초기 중간 저장은 `4945243b`, 파이프라인 이미지는 `eddb85f1`로 이미 원격에 공유했다. 이 안내만으로 마지막 실행까지 공유됐다는 뜻은 아니다.

## 깨끗한 새 폴더에 받기

현재 PC의 미커밋 파일이나 사람 라벨을 초기화하지 않는다. 기존 저장소가 깨끗하지 않으면 새 폴더를 쓰는 것이 간단하다. 아래 `robotable-108-home`은 아직 없는 폴더명으로 지정한다. Git과 Git LFS가 필요하다.

```powershell
$env:GIT_LFS_SKIP_SMUDGE = '1'
git clone --single-branch --branch work/S15P31E109-108-20261020 https://lab.ssafy.com/s15-final/S15P31E109.git robotable-108-home
Remove-Item Env:GIT_LFS_SKIP_SMUDGE
Set-Location robotable-108-home
$b = 'experiments/boundary_detection/20261020_S15P31E109-108_luna_teacher_student'
```

이미 있는 깨끗한 저장소에서는 `git fetch origin work/S15P31E109-108-20261020` 후 해당 브랜치로 전환한다. 로컬 변경 때문에 전환이 거부되면 파일을 보존하고 새 폴더에 받는다.

## 최종 패키지로 학습 재개

최종 패키지는 `student/exports/portable_final_v1/`이다. 사람 기준 모델, validation으로 선택한 `teacher_aux_v2`, 실제400step까지 이어 학습한 `stream_aux_v6`의 best/last를 함께 보존한다. 최신 모델을 계속 학습하려면 아래 명령을 사용한다. 원래 실험은 보존되고 새 `home_continuation_v1` 실행을 만든다.

```powershell
git lfs pull --include="$b/student/exports/portable_final_v1/**" --exclude=
Set-Location "$b/student/exports/portable_final_v1"
python launch.py status --run stream_aux_v6
python resume_home.py --student-root student --context-root . --from-run stream_aux_v6 --run home_continuation_v1 --max-steps 560 --until "2026-10-21T02:00:00+09:00"
```

계속 학습할 모델과 검증상 최선 모델은 다르다. 선택된 `teacher_aux_v2`에서 시작하고 싶으면 `--from-run teacher_aux_v2`로 명시한다. test 결과를 본 뒤 선택 원장을 바꾸지 않았다. 최종 패키지 원격 복구 결과는 [원격 복구 영수증](../validation/remote_portable_final_v1.json)을 따른다. 검증 전에는 이 파일을 완료 증거로 간주하지 않는다.

## 초기 중간 저장본

초기 복구본은 이미 원격에서 새로 내려받아 모든39개 입력 hash를 확인하고 실제160→161step 학습을 수행했다. [원격 복구 영수증](../validation/remote_portable_initial_v2.json)을 따른다. 최종 portable 이름과 커맨드는 17:40 평가 이후의 학생 안내와 최종 영수증을 우선한다.

초기 복구본만 받으려면:

```powershell
git lfs pull --include="$b/student/exports/portable_initial_v2/**" --exclude=
Set-Location "$b/student/exports/portable_initial_v2"
python launch.py status --run teacher_aux_v2
python resume_home.py --student-root student --context-root . --from-run teacher_aux_v2 --run home_continuation_v1 --max-steps 320 --until "2026-10-21T02:00:00+09:00"
```

`--until`은 실제로 원하는 종료 시각으로 정한다. 당일17:39 종료 규칙을 명시적으로 대신하는 새 실행이며 원래 실험을 바꾸지 않는다. 학습기·모델·optimizer·scheduler·난수·데이터 순서·cursor를 계승하고 새 정책/코드/부모 checkpoint의 계보를 기록한다. 같은 새 실행을 또 이어갈 때는 출력 `status.json`의 `resume_command`를 쓴다. 그 명령에는 `--resume`와 실제 데이터·경로·종료시각이 들어 있다.

실제 검증 환경은 Python3.12.12, torch2.14.1+cpu, NumPy2.5.1이다. [환경 기록](../student/environment.json)을 확인한다. 원격 복구 검증은 이 PC의 이 환경에서 수행했으며 집PC 환경 자체를 실행해 본 것은 아니다. 새 모델/인코더 다운로드는 준비된 특징 위의 head 학습 재개에 필요하지 않다.

## 새 Teacher 결과도 추가하기

저장소 루트 기준으로 작업한다. 준비된 `human_v1/data.npz`와 새 Student run의 필요한 LFS 데이터/가중치를 받고, 새 Teacher 판독에 필요한 이미지만 추가로 받는다. 전체 작업 폴더의 LFS를 모두 받으면 간단하지만 용량은 선택 파일보다 크다.

```powershell
git lfs pull --include="$b/**" --exclude=
python "$b/run.py" status
python "$b/run.py" resume
if (Test-Path -LiteralPath "$b/student/signals/STOP_CONTINUOUS") {
    Remove-Item -LiteralPath "$b/student/signals/STOP_CONTINUOUS"
}
python "$b/run.py" prepare --max-jobs 3
```

원본이 아직 LFS 포인터면 큐의 `video_path`에 해당하는 영상만 `git lfs pull --include="정확한 원본 경로" --exclude=`로 복원한 뒤 `prepare`를 재실행한다. 원본 OID를 확인하고 실제720p로 추출하며 기존 프레임과 응답은 재사용한다. 다운로드하지 않은 원본을 처리한 것으로 기록하지 않는다.

Luna를 선택한 Codex 세션에서 아래처럼 이어 작업을 요청한다. 새 PC의 실제 저장소 위치에서 세션을 연다.

> S15P31E109-108을 이어서 진행해줘. README와 queue/state를 읽고, 이미 완료된 응답은 보존해줘. Teacher는 Luna를 요청하고 실제720p·1fps 입력 이미지를 모두 읽어 판독해줘. 실제 모델 신원이 노출되지 않으면 unknown으로 남겨줘. 새 결과는 reviewed:false인 보조 신호로만 쓰고 기존 사람 reviewed:true 상태를 바꾸지 마. 새 작업/종료시각을 명시해 재개하고 체크포인트를 보존해줘.

판독 후 `python "$b/run.py" ingest`로 schema·이미지 SHA·구간·출처를 검증한다. 학생의 `prepare_from_cache.py --dataset 새로운_이름 --archive-only`는 원래 Task91 캐시 대신 준비된 사람 특징과 [원본 검수 보관본](../portable/review_sources/manifest.json)으로 새로운 보조 데이터 버전을 만든다. 존재하는 데이터 버전은 덮어쓰지 않는다. 같은 조건 새160step 비교는 `run_student.py`, 실제 이전 가중치 계승은 `fork_dataset.py`와 학생 재개 안내를 따른다. 코드·데이터·설정 hash 불일치를 강제로 무시하지 않는다.

## 무엇이 보존되는가

- Teacher: 불변91개 큐, 실제 입력 프레임과 SHA, 요청/응답, 검증 상태, 누적 이벤트, 실패/부분 추출 기록.
- 사람 정답: 개별 `reviewed:true` 구간과 정확한32개 JSON/CSV 보관본, author·OID·검수 상태.
- Student: 준비된 데이터와 정규화, 모델·optimizer·scheduler·Python/NumPy/torch RNG·epoch·순서·cursor, best/last·부모 실행·코드/설정/데이터 hash.
- 평가: 평가 전 모델 선택, validation 기록,17:40 이후 test 결과, 독립 매칭/S2 재실행 검사, 원격 공유/복구 증거.

Teacher720p와 Student의 기존224×224 특징 캐시는 다른 조건이다. 이 복구본은 이미 준비된 특징 위의 경계 head를 이어 학습하는 경로를 제공한다. 새 영상의 특징 추출과 전체 영상 처리 지연을 검증한 모델로 주장하지 않는다.
