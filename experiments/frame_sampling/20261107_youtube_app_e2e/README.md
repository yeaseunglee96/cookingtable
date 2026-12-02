# 무작위 YouTube 요리 영상의 앱 판독 실사용 시험

> **상태: 실행 완료, 보고서 작성 완료, 팀 결정 전 제안.**
> Jira [S15P31E109-500](https://ssafy.atlassian.net/browse/S15P31E109-500) (2026-11-08 등록). MR 본문: [MR.md](MR.md).

**보고서(회사 보고용, A4 2쪽):** [report/body.md](report/body.md) ([웹](report/body.html) · [PDF](report/body.pdf)) · **상세본:** [report/detail.md](report/detail.md) · **판단 기록:** [decisions.md](decisions.md) · **사전 등록:** [preregistration.md](preregistration.md)

## 한 줄 결론

- **현재 앱 판독 경로:** 판독은 맞았지만 앱 판정 규칙 때문에 조리 영상 8편 중 3편을 버렸고(요리 아님 2, 읽지 못함 1), 먹방 8편 중 1편을 레시피로 냈다.
- **제안 규칙 R1·R2·R3:** 넣으면 16편이 모두 바르게 나온다. R3만 새 영상으로 사전 등록 확인을 통과했다.
- **Runpod 2B 경로(478 계획):** 2배 빠르지만, 그대로 붙이면 먹방 대부분을 레시피로 만든다.

## 무엇을 했나

1. **영상 고르기:** YouTube 검색 5묶음(seed 20261107). AI100·AI200 원본·채널은 뺐다.
   - AI200 규칙(-291, 컷·카메라 이동·점프컷 검출 + 프레임 확인)으로 60초 이상 연속 고정 장면을 잘랐다.
   - 결과: 조리 8편 + 먹방 대조 8편.
2. **A 현재 앱 경로:** 서버 `StepReader`를 그대로 옮긴 `app_pipeline.py`(Sonnet 5.5 medium, CLI 경유)로 돌렸다.
   - 판정은 앱 `readsteps.ts`를 `judge.ts`로 그대로 실행했다.
3. **B 478 계획 경로:** Runpod RTX 4090에서 Qwen3.5-2B(base·LoRA)로 판독했다(`pod/`).
   - 묶기·이름은 A와 같은 서버 단계를 쓰고(`run_b.py`), 판정도 같다.
4. **내용 확인:** 단계마다 장면 3장을 Luna(`gpt-6-luna`)가 맞음·일부·틀림·불명으로 판정했다(`judge_luna.py`). 정확도가 아니라 모델 사이 일치다.
5. **개선 후보:** 실패 원인에서 R1·R2·R3을 만들었다(`rule_r1.py`, `judge_proposed.ts`).
   - R3은 새 먹방 4편·새 조리 2편으로 사전 등록 확인을 했다.

## 파일

| 경로 | 내용 |
|---|---|
| `collection/` | 검색·화면 검사 코드와 후보 목록, 판단(`decisions.jsonl`), 화면 검사 요약(`screen_summary.json`). `screen.py`는 AI200 `collection/screen.py` 사본(경로 두 줄만 바꿈) |
| `make_clips.py` | 채택 구간 → 클립(AI200 `cut.py`와 같은 ffmpeg 명령) + 3초 프레임 + `selection.json` |
| `selection.json` | 판단한 영상 전부: 출처 URL, 원본·클립 SHA-256, 구간, crop, 묶음(`run1`/`confirm`/`confirm2`) |
| `app_pipeline.py` · `judge.ts` | A 경로(서버 단계 재현 + 앱 판정 코드) |
| `pod/` | Runpod 시작 스크립트와 2B 판독기(435 함수 재사용) |
| `run_a.py` · `run_b.py` | A·B 경로 실행(B는 2B 낱말 그대로 / 앱 어휘 표) |
| `judge_luna.py` · `judge_prompt.txt` | Luna 내용 확인 |
| `rule_r1.py` · `judge_proposed.ts` | 개선 제안 판정(R1·R2·R3, 앱 함수 위에 얹은 사본) |
| `summarize.py` · `show.py` | 결과 모으기·보기 |
| `runs/<경로>/<영상>.json` | 영상별 정리본: 앱 결과, 단계, 제안 판정, Luna 판정, 단계별 시간, 호출 사용량 |
| `runs/pod_run1`, `runs/pod_run2` | 2B 원 출력(창별 원문 포함)과 pod 시간 기록 |
| `jira_draft.md` | Jira Task 초안(연결 복구 뒤 등록) |

영상·장면 이미지·호출 원문 응답은 저장소 밖 작업 폴더(`local-data/youtube_e2e_20261107/`)에 있다. 영상은 SHA-256과 출처 URL, ffmpeg 명령으로 다시 만들 수 있다.

## 코드 읽는 순서

1. `app_pipeline.py`의 `run`
   - `read_every` → `thumbs`(앱 장면) → `sheets`(서버 판) → `ask` 세 번 → `log_text`
   - 이어서 `judge.ts` → 앱 `readsteps.ts judgeReading`
2. `run_b.py`의 `readings`(2B 행 → 앱 판독 행), `map_verb`(어휘 표)
3. `judge_proposed.ts`의 `judgeProposed`: R3 → R1 → 앱 `stepsFromReading` → R2
4. `summarize.py`(표가 어디서 나오는지)

## 2차 시험(D15~D18) 추가 파일

| 경로 | 내용 |
|---|---|
| `check_existing.py` | 팀 판독 기록(AI100 129편 Luna, -493 Sonnet)에 현재 규칙·R1 v2·R3 적용(호출 0) → `runs/existing_*.json` |
| `run_a_extra.py` | 현재 앱 경로를 회사 원본 15편·합성 3편에 실행 |
| `pod/read_yt2.py` · `pod/start2.sh` · `pod/prompt_read_*.txt` | Runpod 3·4차: 2B 지시문 네 판(orig / eat / neutral / neutral_eat) |
| `run_b3.py` · `score_run3.py` | 2B 결과 → 앱 묶기·판정·Luna, 34편 채점 → `runs/run3_scores.json` |
| `gate.py` · `gate_prompt.txt` · `combine_gate.py` | Sonnet 한 판 관문과 "관문 + 2B" 경로 조합 → `runs/gate_scores.json`, `runs/gate_path_scores.json` |

합성 요리 아님 영상 3편은 아래 명령으로 다시 만든다(90초, H.264). 장면은 3초마다 640px로 뽑았다.

```sh
ffmpeg -f lavfi -i "mandelbrot=size=1280x720:rate=30" -t 90 -c:v libx264 -crf 23 -pix_fmt yuv420p synth_mandelbrot.mp4
ffmpeg -f lavfi -i "life=size=1280x720:rate=30:mold=10:ratio=0.2:death_color=#2040a0:life_color=#f0c020" -t 90 -c:v libx264 -crf 23 -pix_fmt yuv420p synth_life.mp4
ffmpeg -f lavfi -i "cellauto=size=1280x720:rate=30:rule=110" -vf "hue=s=0" -t 90 -c:v libx264 -crf 23 -pix_fmt yuv420p synth_cellauto.mp4
```
