# RunPod 판독 서버에서 Claude API로 전환·복귀하는 절차 (S15P31E109-953)

## 결론

- 앱의 자동 단계 나누기는 지금 RunPod L40 Pod `951vod1cvx4yo1`의 학습 27B(작업 871)를 부른다.
- 앱 서버 설정 파일 `/etc/robotable-app/app-service.env`의 **판독 설정 몇 줄만 바꾸고 `robotable-app`을 다시 시작하면** Claude Sonnet API로 넘어간다.
- 같은 방법으로 되돌릴 수 있다.
- 이 문서가 들어간 MR부터 원본 영상 처리기(`AnalysisOriginalProcessor`)가 `READ_BACKEND=anthropic`에서도 켜진다. 그 전에는 `openai` 방식 + `Qwen3.5-27B`일 때만 켜졌다.
- 운영 기본값(RunPod)은 바뀌지 않는다.

## 무엇이 어디를 부르나

| 단계 | 지금(RunPod) | 전환 뒤(API) |
|---|---|---|
| 원본 영상에서 사진 뽑기 | 앱 서버(AWS)의 ffmpeg, 1초마다 1장(최대 3,600장) | 같은 ffmpeg, 3초마다 1장. 긴 영상은 6·9·12초. 최대 `READ_MAX_FRAMES`(기본 320장) |
| ① 판독: 사진마다 동작·재료 | Pod의 Qwen3.5-27B FP8 + 871 학습 가중치 | Claude Sonnet(`claude-sonnet-5-5`, effort medium) |
| ② 구간 묶기 | 같은 Pod 모델 | Claude Sonnet |
| ③ 한국어 단계 이름 | 같은 Pod 모델 | Claude Sonnet |
| 받은 영상 조각을 Pod로 미리 보내기(request-service `SERVICE_RUNPOD_UPLOAD_URL`) | 설정돼 있으면 켜짐 | 비워 둔다(꺼짐) |
| 관리자 대시보드 서버 화면의 '판독 서버(Runpod)' 카드 | Pod 상태 표시 | Pod가 없으면 빈 칸(표시만, 서비스와 무관) |

임베딩 모델은 운영 경로에 없다.

## 전환 전 선행 조건: 새 jar 배포

**이 스위치는 MR !800(커밋 `4455275d47`)부터 들어 있다.** 운영 app-service jar가 그보다 오래된 커밋으로 빌드됐으면, 설정만 바꿔서는 원본 영상 처리가 꺼진다. 그러니 전환 전에 새 jar부터 배포한다.

### 지금 운영 jar는 어느 커밋인가

- 저장소 기록상 마지막 app-service 배포는 **2026-11-17 07:04 KST, master `288210fc0d`**(919 배포)다. 출처는 `docs/handoffs/20261117_optimization/README.md` 5절.
- 그 뒤 기록되지 않은 배포가 있었을 수 있다. 2026-11-19 이 절을 쓴 세션은 서버에 접속하지 못해 확인하지 못했다. 서버에서 읽기만 해서 확인한다:

```sh
sha256sum /opt/robotable-app/app-service.jar; ls -l /opt/robotable-app/
sudo -u postgres psql -d robotable_app_prod -Atc "SELECT max(version::int) FROM app_service.flyway_schema_history WHERE success"
```

- jar 해시를 알려진 빌드와 대조하고, Flyway 번호로 어디까지 들어갔는지 본다. 53이면 `288210fc0d` 무렵이고, 56이면 아래 V54~V56까지 들어간 것이다.

### 함께 나가는 변경 (`288210fc0d` → master, app-service만)

| 커밋 | 무엇 | 위험 |
|---|---|---|
| `336c025ed4` 905 | 검수 이력 delete가 이웃 단계의 시간을 이어받은 모양도 받음 | 낮음 |
| `4448203688` 922 | 요리 점수·미션·배지·알림 제거, 주간 랭킹을 요리 수로 | 앱 화면과 짝. 이미 나간 APK와 맞는지 확인 |
| `0c4d3ede21` 923, **Flyway V54** | 모든 기록에 학습 동의 이벤트 1줄씩 추가(데이터 변경, 기존 이벤트는 그대로) | **되돌릴 수 없는 데이터 추가.** 사용자 결정(11/17) 사항 |
| `fb5fe78b0c`, `4b6f9803ea` 930, **Flyway V55** | 모집 영상 리워드 지급 표·API | 새 표만 만듦 |
| `7b81a09d49`…`dc28bc3814` 938(8개) | 요리 이름을 판독에 쓰지 않음, 대기 시간 표시, 리워드 알림, 표지, 숏폼, 탈퇴 외래 키 | 판독 결과 표지·숏폼 동작이 바뀜 |
| (938 계열) **Flyway V56** | 판독 실패 이유 칸 추가 | 칸만 추가 |
| `4455275d47` 953 | 이 전환 스위치(운영 기본값에는 영향 없음) | 낮음 |
| `3955b083e8` 955 | 참여자가 올린 영상 수를 대시보드·참여 화면에 표시 | 낮음 |

이 목록은 2026-11-19 12:20 KST 기준이다. 배포 전에 `git log --oneline <운영 커밋>..<빌드할 커밋> -- services/app-service`로 다시 본다(다른 세션이 계속 병합 중이다).

### 로컬 빌드·시험 (2026-11-19, master `57f39c5160`, JDK 17, 이 PC)

- `./mvnw -o package`: 시험 499개 중 **2개 실패**(`PaperTestRecruitmentIntegrationTest`, `PaperTestVoiceIntegrationTest`), 20개 건너뜀.
  - 두 시험은 캠페인 종료 시각을 `2026-11-18 23:59 KST`로 고정해 넣는다. 그래서 11/19부터는 캠페인이 끝난 것으로 판정돼 실패한다. **날짜가 지나 깨진 시험이고 코드 결함이 아니다.** 시험의 날짜를 상대 시각으로 고치는 일은 따로 한다.
- `./mvnw -o -DskipTests package`: 11초, `target/app-service-0.1.0-SNAPSHOT.jar` 81,068,970바이트, sha256 `8912c33c44c56d54…57b19`(57f39c5160 빌드).

### 배포 순서 (사람이 서버에서. `deploy/README.md` 1절, 839 배포 기록과 같은 방식)

1. 빌드할 커밋을 정한다. 이 PC에서 `./mvnw -o test`(위 두 시험만 실패하는지 확인) → `./mvnw -DskipTests package` → `sha256sum`.
2. `scp target/app-service-0.1.0-SNAPSHOT.jar <계정>@k15e109.p.ssafy.io:/tmp/app-service.jar`(81MB). 서버에서 해시를 대조한다.
3. 진행 중 판독·요청 0건을 확인한다(`analysis_processing_attempt`의 `finished_at IS NULL`이 0, request-service 처리 중 0).
4. 백업:
   - jar: `sudo cp /opt/robotable-app/app-service.jar /opt/robotable-app/app-service.jar.bak-953-$(date -u +%Y%m%dT%H%M%SZ)`
   - DB: `sudo -u postgres pg_dump -Fc robotable_app_prod > /var/backups/robotable-app/robotable_app_prod-$(date +%Y%m%d-%H%M%S)-before-953.dump`
5. `sudo install -o root -g root -m 644 /tmp/app-service.jar /opt/robotable-app/app-service.jar && sudo systemctl restart robotable-app`
6. 확인:
   - `journalctl -u robotable-app -n 50`에서 Flyway 적용 번호와 "Started"를 본다.
   - `curl -s -o /dev/null -w '%{http_code}' https://k15e109.p.ssafy.io/api/app/v1/me`가 401이다.
   - `/api/v1/capabilities`가 지금과 같다(아직 RunPod 설정).
   - 앱에서 짧은 영상 1편 판독이 끝나는지 본다.

**걸리는 시간·중단:**
- 빌드와 복사 약 5분, 백업 약 1~2분(DB 약 0.5GB, 839 기록).
- 재시작 중 app-service가 멈추는 시간은 약 10~20초다(11/17 재시작 기록: 시작 7초, Flyway V54~V56 추가분은 작음).
- 판독 중인 영상이 있으면 끊기므로 3번을 꼭 지킨다.

**되돌리기:**
- 백업 jar를 `/opt/robotable-app/app-service.jar`로 되돌리고 재시작한다.
- 이전 jar는 새 Flyway 번호(V54~V56)를 "미래 버전"으로 보고 넘어간다(`FEED_20261117.md` 3절과 같은 이유). 단, V54가 넣은 학습 동의 이벤트는 남는다.
- DB까지 되돌려야 하면 4번의 덤프로 복원한다. 이때 그 사이 들어온 기록은 사라진다.

**이 배포는 RunPod 설정을 그대로 둔 채 먼저 해 둘 수 있다.** 새 jar도 `READ_BACKEND=openai`면 지금과 똑같이 동작한다. 그러면 실제 전환 때는 설정만 바꾸고 재시작 한 번으로 끝난다.

## 전환 순서 (Pod를 끄기 전에 한다)

0. **새 jar 배포 확인:** 위 "전환 전 선행 조건"을 먼저 끝낸다(운영 jar가 `4455275d47` 이후 커밋인지).
1. **키 확인(사용자):**
   - 서버 설정 파일에 `ANTHROPIC_API_KEY`가 있는지 이름만 확인한다:
     `sudo grep -c '^ANTHROPIC_API_KEY=.' /etc/robotable-app/app-service.env` → 1
   - 그 키 계정의 결제 수단과 사용 한도는 Anthropic 콘솔 Billing·Limits 화면에서 키 주인이 확인한다.
2. **진행 중 판독 0건 확인:** 관리자 대시보드 통계 화면, 또는 `analysis_processing_attempt`에 `finished_at IS NULL`인 행이 없는지 본다.
3. **백업:** `sudo cp /etc/robotable-app/app-service.env /etc/robotable-app/app-service.env.bak-$(date +%Y%m%d%H%M)-runpod`
4. **앱 서버 설정 바꾸기**(`/etc/robotable-app/app-service.env`):

   | 키 | 지금 | 전환 뒤 |
   |---|---|---|
   | `READ_BACKEND` | `openai` | `anthropic` |
   | `READ_MODEL` | `Qwen/Qwen3.5-27B-FP8` | `claude-sonnet-5-5`(또는 줄 삭제) |
   | `READ_EFFORT` | (없음) | `medium`(없으면 기본값 medium) |
   | `READ_ADAPTER` | `s15p31e109-871-grouping-ft` | 줄 삭제(Claude에는 학습 가중치가 없다) |
   | `READ_BASE_URL`, `READ_API_KEY`, `READ_OPENAI_*` | Pod 주소·비밀 | 그대로 두어도 쓰이지 않는다(복귀용으로 남겨 둠) |
   | `READ_MAX_FRAMES` | (없음 또는 값) | 없으면 320. 한 편 최대 사진 수이자 비용 상한 |
   | `READ_ENABLED`, `APP_ANALYSIS_PROCESSING_ENABLED`, `APP_ANALYSIS_VERIFICATION_ENABLED` | `true` | 그대로 `true` |

   `READ_MODEL`에 Qwen 이름이 남아 있으면 원본 처리기가 일부러 꺼진다. Claude에 없는 모델 이름을 보내지 않기 위해서다.
5. **request-service 설정**: `SERVICE_RUNPOD_UPLOAD_URL`·`SERVICE_RUNPOD_UPLOAD_KEY`가 있으면 두 줄을 비우거나 주석 처리한다. `SERVICE_RECIPE_VERIFIED_MAX_DURATION_SECONDS=3600`은 그대로 둔다.
6. **다시 시작**: `sudo systemctl restart robotable-app`. request-service를 고쳤으면 그것도 다시 시작한다.
7. **확인**:
   - `curl -s https://k15e109.p.ssafy.io/api/v1/capabilities`(로그인 토큰 필요)가 `recipe_steps_available=true`, `recipe_steps_verified_max_duration_s=3600`을 돌려준다.
   - 앱 서버 로그에 `stepReader` 생성 오류가 없다.
   - 짧은 시험 영상(1~3분) 1편을 앱으로 올려 결과 단계가 생기는지 본다. 이때 `read_usage` 표에 `model`이 `claude-sonnet-…`로 남는다.
   - 관리자 대시보드 '모델 판 이력'에 새 판 번호가 생긴다(모델·효과 수준·어댑터가 바뀌므로 `build_id`도 바뀐다).

## 되돌리기

백업한 설정 파일을 되돌리고(`READ_BACKEND=openai`, `READ_MODEL=Qwen/Qwen3.5-27B-FP8`, `READ_ADAPTER=s15p31e109-871-grouping-ft`), `robotable-app`을 다시 시작한다. Pod가 살아 있어야 한다.

## 바뀌는 점(전환 전에 알 것)

- **사진 간격:**
  - 3초 간격이 된다(긴 영상은 최대 12초). 판독 줄도 1초 단위가 아니라 3초 이상 단위로 저장된다.
  - "1초 1장" 로봇 라벨 수집 목표에는 못 미친다. Claude로 1초 간격을 하려면 코드(`StepReader.EVERY`)와 비용(약 3배)을 다시 정해야 한다.
- **비용:** 호출마다 요금이 든다.
  - 영상 1분당 약 0.018~0.028달러(기존 실험 708·701의 3초 간격 기준).
  - 한 편 상한은 사진 320장 분량, 약 0.3~0.45달러다.
  - 사람당·하루 한도는 `READ_PER_USER_DAY`·`READ_TOTAL_DAY`로 건다(기본은 사실상 무제한).
- **속도:** 영상 1분당 약 7~15초다. 지금 L40 1초 간격은 약 55~61초다. 요청 서비스는 지금처럼 한 번에 한 편씩 처리한다.
- **품질**(3초 간격, 사람 라벨 23편 기준, 높을수록 좋음):

  | 값 | Sonnet | 학습 27B(실험 731, 운영 871의 앞 판) |
  |---|---:|---:|
  | 3인칭 16편 재료 맞은 초 비율 | 0.711 | 0.775 |
  | 경계 맞음 | 0.814 | 0.856 |
  | 단계 안 같음 | 0.516 | 0.540 |
  | 1인칭 7편 재료 | 0.713 | 0.627 |

  차이의 95% 구간은 대부분 0을 포함한다(`docs/experiment-tree/20261111/decision_table_20261114.md`).

## RunPod 쪽에서 Pod를 끄기 전에 확인할 것

- Pod `951vod1cvx4yo1`의 디스크(130GB)에만 있는 것이 없는지 확인한다. 운영 가중치 `/workspace/hf-871/model_fp8`의 원본은 볼륨 `f1fzlowvs2`와 S15P31E109-951의 LFS 이전 대상이다.
- 볼륨 `f1fzlowvs2`(350GB)는 Pod와 별도로 요금이 나간다. 볼륨의 유일본이 LFS로 옮겨졌는지(S15P31E109-951) 확인한 뒤에 정리한다.
- 잔액이 0이 되면 RunPod이 Pod를 멈춘다. 볼륨도 잔액이 없으면 지워질 수 있다. 전환은 잔액이 남아 있을 때 한다.
