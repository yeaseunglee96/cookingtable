# 다음 세션 인계 (2026-11-08 낮 작성, 노트북 종료 전)

## 지금 상태 한눈에

| 작업 | Jira | 브랜치 · MR | 상태 |
|---|---|---|---|
| EK100 판독기 비교 + 2B 학습 9사이클 | [S15P31E109-499](https://ssafy.atlassian.net/browse/S15P31E109-499) | `exp/ek100-2b-reading-20261107` · [!396](https://lab.ssafy.com/s15-final/S15P31E109/-/merge_requests/396) Draft | 완료, 코드 읽기 자료만 남음 |
| YouTube 앱 판독 실사용 시험(D0~D21) | [S15P31E109-500](https://ssafy.atlassian.net/browse/S15P31E109-500) | `exp/youtube-app-e2e-20261107` · [!397](https://lab.ssafy.com/s15-final/S15P31E109/-/merge_requests/397) Draft | 완료, 코드 읽기 자료만 남음 |
| 2B 0.60 정체 넘기(이 폴더) | [S15P31E109-501](https://ssafy.atlassian.net/browse/S15P31E109-501) | `exp/S15P31E109-501-2b-plateau` · [!398](https://lab.ssafy.com/s15-final/S15P31E109/-/merge_requests/398) Draft(대상 = !396 브랜치) | 잠금 완료(돌파 없음), 코드 읽기 자료만 남음 |

- 모든 커밋은 push됨(위 세 브랜치 + 이 문서). Runpod pod 0대. axMap 선점 없음(이 문서 작성 뒤 반납).
- Runpod 예산: 사용자가 501에 준 $10 중 약 $4.9 사용(Pod 시간×단가, 청구 반영 지연). **남은 약 $5로 아래 640px 앱 시험을 하기로 함**(사용자 2026-11-08 "다음에 이어서 640 테스트").
- 세 Task 모두 Jira "해야 할 일" 상태. 닫지 않는다(코드 읽기 자료 미준비, 팀 결정 전 제안).

## (완료 2026-11-08 오후) 640px 앱 시험 → 500 D22·D23: 앱 판독은 448px 유지. 아래는 당시 계획 원문

## 다음 할 일: 640px 판독이 앱 단계 이름을 낫게 하는가

**왜:** 501에서 640px 장면은 EK100 경계 점수(잠금)는 그대로였지만 대상 F를 올렸다(1초 학생 0.563 → 0.574). 앱 단계 이름은 대상 이름 질에 달려 있으니, 앱 경로에서는 이득일 수 있다.

**기준선(이미 있음):** 500의 D18·D20·D21. 관문 + 2B(지금 LoRA = 435 ep2) 경로에서 YouTube·회사·합성 34편, 결과 종류 33/34, 단계 이름 Luna "틀림" **8개**(D20 EK 학습 어댑터 10, D21 섞기 17). 판정은 `judge_luna.py`(Luna 구독), 재판정 흔들림 3 → 2(`rejudge.py`).

**좋은 소식: 새 장면이 필요 없다.** YouTube 클립 장면은 이미 640px로 볼륨에 있다(`make_clips.py`가 `scale=640:-2`). 2B가 448px로 줄여 읽었을 뿐이다.
- 볼륨 장면: `s15p31e109-yte2e/frames.tar`, `s15p31e109-yte2e-run2/frames.tar`, `s15p31e109-yte2e-run3/synthetic_frames.tar`. 회사 15편은 `start6.sh`가 pod 안에서 원본(LFS)으로 640px 장면을 만든다.
- 448px로 줄이는 곳: `c435/day7_overlap_id/read_overlap_id.py`의 `conv()` → `vr.frame(v, t, 448)`.

**순서(youtube_e2e 워크트리, 500 폴더 `experiments/frame_sampling/20261107_youtube_app_e2e/`):**
1. axMap 선점 → `decisions.md`에 **D22 사전 등록**을 먼저 커밋. 갈래와 기준:
   - `lora640`: 지금 LoRA(435 ep2)를 640px로 판독(학습 없음). 비교 = D18 지금 LoRA 448px(틀림 8).
   - (선택) `t4_640`: 499 T4 ep4 어댑터(`s15p31e109-ektrain3/out/train_t4/ckpt_ep4`)를 640px로.
   - 통과 기준 예: 결과 종류 33/34 이상 유지, Luna 틀림 < 8이면 "640px 이득".
2. `pod/read_yt2.py`를 복사해 `read_yt3.py`에 `--width`(기본 448)를 넣는다. `conv`를 자체 함수로 두고 `vr.frame(v, t, width)`를 부른다(501 `pod/read_w.py`와 같은 방식). `max_lora_rank=16`이면 435 ep2·T4 모두 됨.
3. `pod/start7.sh` = `start6.sh` 복사 + `read_yt3.py --width 640`. 볼륨 새 폴더(`s15p31e109-yte2e-run7`)에만 쓰고, 자동 삭제(LIMIT_MIN 60~90). GPU는 RTX 5090($1.19/h) 또는 PRO 4500($0.72/h), EU-RO-1, 볼륨 `f1fzlowvs2`. 판독만이라 30~40분, 약 $1 예상.
4. 결과 → 기존 D20·D21과 같은 순서: `combine_gate.py`(관문 결합) → `score_run3.py` → `judge_luna.py`로 단계 이름 판정(구독 호출, 사용량 기록) → `decisions.md` D22 결과.
5. 500 MR !397 본문·Jira 500에 결과 댓글, 회사 보고서(`report/body.md`)에 한 줄 추가 여부 판단.

## 지켜야 할 것(이 사용자)

- 한국어로 답한다. 커밋·MR·Jira 제목은 `tools/title_policy/check.py`로 검사.
- 비밀키는 사용자 환경 변수(RUNPOD_API_KEY, RUNPOD_S3_ACCESS_KEY, RUNPOD_S3_SECRET_KEY, ANTHROPIC_API_KEY)에서만 읽고 출력하지 않는다.
- 사람 라벨링 금지, Robotable 정답지는 시험 정답으로 쓰지 않는다, 영상은 쓰고 나서 지운다.
- 커밋은 `git add --sparse`(이 워크트리는 sparse checkout), 커밋 전에 axMap 선점(45분 만료 주의).
- Jira·GitLab은 이 PC의 Atlassian MCP가 옛 v1 주소라 실패한다. 2026-11-08에는 **내장 브라우저**로 사용자가 로그인한 뒤 REST(`/rest/api/2/...`, `X-Atlassian-Token: no-check`)와 GitLab API(`X-CSRF-Token`)로 처리했다.
- Python: 채점은 `local-data/venv-ek100-gpu/Scripts/python.exe`(torch 있음). 기본 python에는 torch 없음.

## 로컬에만 있는 것(다른 PC에는 없음)

- 회사 보고서: 바탕화면 `로보터블_앱판독_2B학습_보고_20261108.pdf`·`.html`(생성 스크립트는 세션 임시 폴더에만 있었음).
- 비공개 의사결정 트리: `design_proposals/야간_의사결정_트리_20261107.md`(1~3부). 사용자가 보여 달라고 할 때만 보여 준다.
- 사례 조사 원본: `design_proposals/소형모델_특수목적_이식_사례10_20261108.md`(사본은 이 폴더 `survey_cases10.md`로 push됨).
- 판독 원 출력: `local-data/ek100_2b_20261107/pod_out501a·b·c`(정리본은 `runs/`로 push됨).
