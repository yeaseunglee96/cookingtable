# 27B 단일 Pod 서빙

이 디렉터리는 S15P31E109-783의 Pod 기동 자료다. 운영 앱은 원본을 AWS에 올리고, AWS가 1fps 프레임을 만든 뒤 이 Pod의 `Qwen/Qwen3.5-27B-FP8`에 판독을 요청한다. Pod에는 원본 영상을 영구 저장하지 않는다.

## 준비와 실행

1. L40 48GB 한 대를 먼저 찾고, 재고가 없을 때 RTX A6000 48GB 한 대를 사용한다. 두 번째 Pod나 A100을 만들지 않는다. Pod의 외부 포트는 `8100/http`와 관리용 `22/tcp`만 연다.
2. `RUNPOD_PROXY_KEY`를 길이 32자 이상의 무작위 비밀로 Pod 환경에 전달한다. 같은 값을 AWS app-service의 비공개 `READ_API_KEY`에 설정한다. Git·앱·로그에는 넣지 않는다.
3. `serve.sh`와 `proxy.py`를 Pod에 복사하고 `bash serve.sh`를 실행한다. 기본 `MAX_MODEL_LEN=114688`, `GPU_MEMORY_UTILIZATION=0.94`다. 모델은 `/workspace/hf`에 내려받아 Pod 재시작 때 재사용한다.
4. `https://<pod-id>-8100.proxy.runpod.net/health`가 200이고, 비밀 키가 있는 `/v1/models`와 짧은 판독이 성공한 뒤 AWS 앱 서비스의 `READ_BASE_URL=https://<pod-id>-8100.proxy.runpod.net/v1`, `READ_ENABLED=true`를 적용한다. 함께 `READ_BACKEND=openai`, `READ_MODEL=Qwen/Qwen3.5-27B-FP8`, `READ_OPENAI_EVERY=1`, `APP_ANALYSIS_PROCESSING_ENABLED=true`, `APP_ANALYSIS_VERIFICATION_ENABLED=true`를 확인한다. 마지막 검증 플래그가 빠지면 27B 판독과 앱 DB 저장은 성공해도 요청 서비스의 산출물 게시가 실패한다.
5. 요청 서비스의 `SERVICE_RECIPE_STEPS_ENABLED=true`, `SERVICE_RECIPE_AUTO_ENABLED=true`, `SERVICE_RECIPE_VERIFIED_MAX_DURATION_SECONDS=3600`과 두 내부 루프백 URL을 확인한다. `/api/v1/capabilities`가 `recipe_steps_available=true`, `recipe_steps_verified_max_duration_s=3600`을 보고하는지 확인한 뒤 원본 업로드부터 결과 다운로드까지 시험한다.

프록시는 허가된 `/v1/chat/completions`와 `/v1/models`만 전달한다. vLLM 자체는 `127.0.0.1:8101`에만 묶어 둔다. vLLM의 기본 API 키는 다른 경로를 보호하지 않으므로 공개 포트에 직접 연결하지 않는다. 프록시의 `/health`는 모델 상태만 응답한다.

이 자료만으로 긴 영상·동시 사용자·AWS 저장·대기 중 학습이 검증된 것은 아니다. 같은 Pod에서 대기 중 학습을 돌릴 때는 서빙 중인 요청이 끝난 뒤 모델 프로세스를 내리고, 학습 중 새 요청을 받을 수 있는 중단·복원 절차와 자원 측정을 별도로 확정해야 한다.

## 유휴 학습 후보 (S15P31E109-793, 운영 미적용)

새 `idle_training.py`는 프록시 안에서 요청 수를 세고, 일정 시간 요청이 없으면 vLLM을 내린 뒤 **설정된 학습 명령만** 실행한다. 인증된 판독 POST가 들어오면 학습 프로세스 그룹에 종료 신호를 보내고, 체크포인트 확인 파일이 갱신됐는지 확인한 다음 27B를 다시 띄워 요청을 전달한다. 유휴 학습은 기본적으로 꺼져 있다. 학습이 비정상 종료되거나 체크포인트 확인에 실패하면 자동 재학습을 중단하고 서빙을 복원한다.

`IDLE_TRAIN_ENABLED=true`를 설정하기 전에는 다음을 모두 실제 L40에서 확인해야 한다. 이 저장소의 기존 27B 학습 스크립트는 종료 신호를 받았을 때 체크포인트를 저장하지 않고, 기존 실행의 GPU 메모리는 최대 64GB였다. 따라서 지금 있는 스크립트를 학습 명령으로 넣으면 안 된다.

1. 48GB L40에서 후보 학습 명령의 GPU 최대 사용량과 OOM 여부를 측정한다. 서빙과 학습은 동시에 메모리에 올리지 않는다.
2. 학습 명령이 종료 신호를 받으면 모델·옵티마이저·진도 상태를 원자적으로 저장하고 `IDLE_TRAIN_CHECKPOINT_ACK` 경로의 확인 파일을 새로 쓰도록 만든다. 재실행 시 그 상태를 이어 읽는 시험도 한다.
3. 모의 요청, 긴 요청, 연속 요청에서 체크포인트 손상·요청 유실·중복이 없는지와 27B 재기동 시간을 잰다. 재기동은 즉시 완료되지 않으며, 현재 AWS 호출 제한보다 오래 걸리면 앱의 대기열/재시도 계약을 먼저 바꿔야 한다.
4. 검증 뒤에만 `IDLE_TRAIN_ARGV_JSON`을 인자 배열 JSON으로, `IDLE_TRAIN_CHECKPOINT_ACK`를 학습 확인 파일로, `IDLE_TRAIN_AFTER_SECONDS`를 유휴 기준으로 설정한다. 쉘 문자열을 실행하지 않는다. `TRAIN_STOP_GRACE_SECONDS` 안에 학습이 끝나지 않으면 강제 종료하고 자동 재개를 막는다.

현재 코드는 요청 선점과 서빙 복귀의 첫 구현이다. 격리 Linux 컨테이너의 시험 4개는 통과했지만 실제 L40·학습 체크포인트 재개·운영 앱 시간 제한은 아직 검증되지 않았다. 따라서 이 브랜치를 운영 Pod에 복사하지 않는다.
## 유휴 시간 대기열 실행기 (S15P31E109-805, 마디 4-31)

27B를 내리지 않고, 앱 판독 요청이 없을 때만 실험 나무의 판독형 과제를 같은 vLLM에 낮은 우선순위로 보낸다. 학습처럼 모델을 바꿔야 하는 과제는 위의 793 장치가 맡는다.

- `serve.sh`는 vLLM을 `--scheduling-policy priority`로 띄운다. 앱 요청은 `priority` 없이 오므로 0이고, 실행기는 10을 붙인다(값이 작을수록 먼저).
- `proxy.py`는 인증된 앱 POST의 처리 중 수와 마지막 시각을 `/dev/shm/robotable-app-activity.json`에 쓴다. 30초마다 `written_at`을 갱신한다.
- `idle_queue/runner.py`는 처리 중 0건이고 마지막 앱 요청 뒤 120초가 지났을 때만 항목 하나를 보낸다. 보내는 중 앱 요청이 들어오거나 활동 파일이 120초 넘게 갱신되지 않으면 연결을 끊어 vLLM이 배경 요청을 취소하게 하고, 나중에 같은 항목을 다시 보낸다.
- 체크포인트는 과제 폴더의 `results/<id>.json`이다. 재시작하면 끝난 항목은 건너뛴다. 세 번 실패한 항목은 `failed/`에 둔다. `/workspace/robotable-idle/STOP` 파일을 만들면 현재 항목을 끊고 멈춘다.
- Pod 위치: `/workspace/robotable-idle/` (`queue.json`, 과제 폴더, `status.json`, 과제별 `events.jsonl`). 실행: `cd /workspace/robotable-idle && setsid nohup python3 runner.py > runner.log 2>&1 &`.
- 과제 추가: 과제 폴더에 `items.jsonl`(한 줄에 `{"id", "body"}`)을 만들고 `queue.json`의 `jobs`에 이름을 넣는다. `body`는 운영 모델 이름 `Qwen/Qwen3.5-27B-FP8`을 쓰는 OpenAI chat 요청이다.
