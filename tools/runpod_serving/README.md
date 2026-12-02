# Runpod 처리기: 영상 사진 묶음 → 구간별 재료, 사진별 (동작, 대상), 영상별 재료 목록

S15P31E109-564, 실험 나무 마디 `4-4`(최신 파이프라인과 모델을 Runpod에서 서빙할 준비). 앱·앱 서버는 고치지 않았다. 앱 서버가 이 처리기를 부르게 하는 일은 사용자가 한다(조사 문서 `docs/experiment-tree/20261111/node_4-4_serving_prep.md` 끝 절).

## 1. 무엇이 어디서 도나

Runpod GPU 포드 하나 안에서 세 프로그램이 돈다. 포드는 네트워크 볼륨 `f1fzlowvs2`(EU-RO-1)를 `/workspace`에 붙인다.

| 프로그램 | 포트 | 하는 일 |
|---|---|---|
| vLLM 서버 `ingr` | 8001(포드 안에서만) | 재료 모델: 기본 2B(Qwen3.5-2B)에 마디 1-다-1 가지 A 어댑터를 합친 모델. 영상별 재료 목록 만들기와 구간마다 고르기(마디 1-다-3 가지 (가)). **잠정(provisional)**: 공개 요리 영상 11편에서는 기준을 넘었지만 처음 보는 채널 35클립(마디 1-잠-1)에서 기준을 못 넘어 2026-11-12 00:31 채택이 취소됐다. 지금까지 잰 것 가운데 가장 낫다 |
| vLLM 서버 `action` | 8002(포드 안에서만) | 동작 모델: 기본 2B(FP8) + 어댑터 `t4ep4`. 3초 사진 8장 창마다 사진별 (동작, 대상, 상태)(S15P31E109-499의 서빙 후보, 채택 아님) |
| 처리기 `server.py` | 8000(Runpod 프록시로 밖에 열림) | 비밀 값 확인 → `pipeline.py`로 두 모델을 불러 한 번의 요청에 답한다 |

밖에서 부르는 주소: `https://<포드ID>-8000.proxy.runpod.net/v1/process`.

## 2. "지금 최신"은 `latest.json` 하나가 정한다

- 실제로 쓰이는 파일은 **볼륨의 `s15p31e109-serving/latest.json`**이다. 처리기는 시작할 때 이 파일만 읽어 어떤 모델·어댑터·지시문·사진 크기를 쓸지 정한다. 이 폴더의 `latest.json`은 저장소 사본이다.
- 처음 시작할 때 볼륨에 `latest.json`이 없으면 코드 폴더의 사본을 복사한다. 이미 있으면 덮어쓰지 않는다.
- 최신을 바꾸는 법: 볼륨의 `latest.json`에서 판 이름(`version`)과 바꿀 단계의 모델·어댑터 경로를 고치고 포드를 다시 띄운다. 재료 모델 경로에 합친 모델이 없으면 시작 스크립트가 어댑터를 합쳐 그 경로에 저장한다. 지시문을 바꾸면 `prompts/`의 파일과 `latest.json`의 `sha256`을 함께 고친다(다르면 처리기가 시작하지 않는다).
- 모든 답에 `version`, `stage_status`(단계별 `adopted`/`provisional`/`candidate`/`none`), `build`(단계별 모델·어댑터·지시문 해시·사진 크기)가 붙는다. 앱은 `stage_status`를 보고 결과를 쓸지 고른다. 사용자 피드백을 판과 구간에 잇는 데도 쓴다(마디 `4`).
- 볼륨이 가득 차 합친 모델을 볼륨에 저장하지 못하면 `merge_model.py`가 포드 디스크(`/root/serving_fallback/`)에 저장하고 `launch.py`가 그 경로를 쓴다(2026-11-12 00시대 시험이 이 경우였다. 01:10 볼륨을 200GB로 늘린 뒤 01:18 볼륨에 저장됐고, 이제 포드를 띄우면 합치기를 건너뛴다). 이때는 포드를 새로 띄울 때마다 약 30~40초 다시 합친다. 합친 파일의 해시는 `latest.json`의 `model.expected`에 있다.

## 3. 파일

| 파일 | 하는 일 |
|---|---|
| `start.sh` | 포드 시작 명령. 볼륨 사용량 기록, 비밀 값 파일 만들기(없을 때만), vLLM 설치, 합친 모델 확인·만들기, `launch.py` 실행 |
| `merge_model.py` | 재료 어댑터를 기본 2B에 합쳐 볼륨에 저장하고 파일별 크기·SHA-256을 `merge_report.json`에 적는다 |
| `launch.py` | `latest.json`의 `servers`대로 vLLM 서버를 차례로 띄우고, 준비되면 `server.py`를 띄운다. 시각은 로그 폴더 `timings.tsv` |
| `server.py` | HTTP. `GET /health`(인증 없음), `POST /v1/process`(인증 필요) |
| `pipeline.py` | 요청 하나 처리(사진 풀기 → 구간 → 목록 → 고르기, 동작 판독 → 초별 표) |
| `prompts/` | 지시문 세 개(앞 실험에서 글자 그대로 복사) |
| `test_request.py` | 이 PC에서 실제 요청을 보내고 1-다-3 답과 맞춰 보는 시험 |

실제 요청·응답 예와 시험 결과: `runs/20261112_L4_test/`, 볼륨 저장 모델로 띄운 시험 `runs/20261112_PRO4500_volume_model/`(조사 문서 2·4절).

로그: 볼륨 `s15p31e109-serving/logs/<UTC 시각>_<포드ID>/`(`timings.tsv`, `df.txt`, `pip_vllm.log`, `merge.log`, `vllm_ingr.log`, `vllm_action.log`, `server.log`, `requests.jsonl`). `requests.jsonl`에는 시각·영상 ID·사진 수·시간·토큰 수만 쓰고 사진과 답은 쓰지 않는다.

## 4. 요청과 응답

요청(`POST /v1/process`, 헤더 `Authorization: Bearer <비밀 값>`, `Content-Type: application/json`):

```json
{
  "video_id": "앱의 영상 식별값(선택)",
  "every": 3,
  "frames": [{"t": 0, "jpeg_b64": "<JPEG를 base64로>"}, {"t": 3, "jpeg_b64": "..."}],
  "segments": [{"a": 0, "b": 3, "t": 0}],
  "stages": ["ingredients", "action"]
}
```

- `frames`: 앱이 지금 올리는 것과 같은 것(시각 `t`초가 붙은 JPEG). 최대 200장(`latest.json` `limits.max_frames`). 순서는 상관없다(시각으로 정렬).
- `segments`(선택): 구간 `[a, b)`와 대표 사진 시각 `t`(`frames`에 있어야 함). 없으면 사진 한 장을 구간 하나로 본다(`segmentation: "per_frame"`). 구간 나누기는 아직 채택된 방식이 없다.
- `stages`(선택): 기본은 둘 다.
- 사진 크기: 재료 고르기에는 **받은 JPEG를 그대로** 넘긴다(마디 `4-3`). 목록 만들기는 긴 변 448로 줄인 사진 최대 25장(구간이 25개 이하면 구간 대표 사진, 넘으면 고르게 25장). 동작 판독은 가로 448로 줄인 사진 8장씩(그 후보를 잰 조건 그대로).

응답(200):

```json
{
  "version": "svc-20261112-a", "video_id": "...", "segmentation": "caller",
  "stage_status": {"ingredients": "provisional", "action": "candidate", "segmentation": "caller"},
  "n_frames": 25, "n_segments": 25,
  "ingredients": ["onion", "apple", "knife", "cutting board"],
  "segments": [{"a": 0, "b": 3, "t": 1, "ingredient": "onion", "ingredient_raw": "{\"object\": \"onion\"}"}],
  "frames": [{"t": 1, "verb": "cut", "object": "onion", "state": "", "visibility": "observed"}],
  "timeline": [{"t": 1, "verb": "cut", "object": "onion", "ingredient": "onion"}],
  "usage": {"ingredient_list": {"calls": 1, "in_tokens": 0, "out_tokens": 0}, "ingredient_pick": {}, "action_read": {"windows": 4, "failed_windows": 0}},
  "timing_ms": {"ingredient_list_ms": 0, "ingredient_pick_ms": 0, "action_read_ms": 0, "total_ms": 0, "server_ms": 0},
  "build": {"version": "svc-20261112-a", "stages": {"...": "단계별 모델·어댑터·지시문 해시"}},
  "errors": []
}
```

- `ingredients`: 영상별 목록(재료와 도구가 한 목록, 소문자·중복 없음). 앱 서버의 `step_read_log.ingredients`(V25)에 그대로 넣을 수 있다.
- `segments[].ingredient`: 그 구간에서 손이 다루는 것. 목록 안의 이름, `none`(손이 다루는 것 없음), `other`(목록에 없음) 가운데 하나. 해석하지 못하면 빈 문자열.
- `frames[]`: 동작 판독. 창 하나를 두 번(첫 시도 + 다시 1번) 읽어도 형식이 틀리면 그 창의 사진은 `read_failed: true`.
- 오류: 401(비밀 값 틀림), 400(사진을 못 읽음 등, `error`에 이유), 503(모델 서버가 아직 준비 안 됨), 500(그 밖).

## 5. 띄우고 끄기

포드(Runpod MCP `create-pod` 또는 콘솔에서 같은 값으로):

```json
{"name": "s15p31e109-serving", "cloud": "SECURE", "dataCenterIds": ["EU-RO-1"],
 "gpu": {"id": "NVIDIA RTX PRO 4500 Blackwell", "count": 1},
 "image": "runpod/pytorch:1.0.2-cu1281-torch280-ubuntu2404", "disk": 40, "ports": ["8000/http"],
 "mounts": {"network": [{"volumeId": "f1fzlowvs2", "path": "/workspace"}]},
 "args": "{\"entrypoint\":[\"/bin/bash\",\"-c\"],\"cmd\":[\"bash /workspace/s15p31e109-serving/code/start.sh\"]}"}
```

- GPU는 32GB 이상을 권한다(두 vLLM 서버가 각각 GPU 메모리의 42%를 쓴다). RTX 5090이나 RTX PRO 4500. 시험할 때는 `"env": {"LIMIT_MIN": "90"}`을 더하면 90분 뒤 포드가 스스로 지워진다.
- 준비 확인: `GET https://<포드ID>-8000.proxy.runpod.net/health`가 `"ready": true`.
- 끄기: 포드를 지운다(`delete-pod`). 볼륨의 모델·`latest.json`·비밀 값·로그는 남는다.
- 서버리스(요청이 없으면 꺼짐)는 아직 만들지 않았다. 필요한 것은 조사 문서 5절.

## 6. 비밀 값

- 위치: 볼륨 `s15p31e109-serving/secret/api_key`(포드 안 `/workspace/s15p31e109-serving/secret/api_key`, 권한 600). 첫 시작 때 포드 안에서 만들어지며 화면·로그·저장소에 쓰지 않는다.
- 앱 서버에 넣을 때: 볼륨 S3로 읽어(`RUNPOD_S3_*` 키 필요) 앱 서버의 비밀 환경 변수에 넣는다. 파일을 지우고 포드를 다시 띄우면 새 값이 만들어진다(바꾸기).

## 7. MP4 조각 선전달 준비

`request-service`의 기존 16MiB 조각 업로드는 그대로 사용한다. `SERVICE_RUNPOD_UPLOAD_URL`과 `SERVICE_RUNPOD_UPLOAD_KEY`를 서버 전용 환경 변수로 설정한 경우에만 `RunpodUploadRelay`가 수락된 조각을 Runpod 처리기로 보낸다. URL은 HTTPS여야 한다. 이 설정을 하지 않으면 선전달 기능은 꺼진다. 처리기의 `SERVING_UPLOAD_ROOT`는 재시작 후에도 남는 볼륨 경로여야 한다.

처리기는 `/v1/uploads`에서 전체 크기·SHA-256·조각 크기·업로드 ID를 등록하고, `PUT /v1/uploads/{id}/parts/{index}`에서 `X-Part-Sha256`을 검사한다. `GET /v1/uploads/{id}`는 실제 보관된 조각 목록을 반환한다. 서버는 이 목록을 읽어 빠진 조각만 다시 보낸다. 같은 번호·같은 바이트 재전송은 성공하고, 서로 다른 바이트는 거절한다. 최종 `POST /v1/uploads/{id}/finalize`는 모든 조각과 전체 SHA-256, 완성된 영상의 `ffprobe` 길이·영상 스트림을 검사한 뒤에만 `finalized`가 된다.

원본 서버가 동의 철회 등으로 업로드를 삭제하면 다음 전달 순회에서 `DELETE /v1/uploads/{id}`를 보낸다. 원격 수신기는 먼저 삭제 표시를 기록하고 조각을 지운다. 전송 중이던 오래된 등록·조각 요청은 이 표시 때문에 다시 받아들이지 않는다. 원격 연결이 끊기면 삭제 요청은 다음 순회에 재시도되므로, 운영자는 이 지연 동안 원격 사본이 남을 수 있음을 감시해야 한다.

**선전달은 분석 시작을 뜻하지 않는다.** 기존 `/v1/process`는 시각이 붙은 JPEG 사진 묶음을 받는다. 새 MP4 수신 경로는 조각을 보관할 뿐이며, `finalized` 이전에는 일부 MP4를 영상처럼 해독하거나 모델을 호출하지 않는다. 실제 분석 호출은 확정된 모델·지시문·파이프라인 버전과 `read_id` 기록 계약을 적용하는 별도 연결이 필요하다. 이 코드만 배포해도 고객에게 분석 결과가 자동 생성되지는 않는다.
