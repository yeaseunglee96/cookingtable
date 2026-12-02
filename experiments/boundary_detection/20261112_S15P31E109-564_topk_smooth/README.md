# 마디 1-아: 후보 이름 확률을 이웃 구간과 이어 붙이기 (S15P31E109-680)

**한 줄 결론:** 2B가 틀린 구간의 맞는 이름은 확률 2~5등 안에 자주 있었지만(35클립 천장 0.925), 이웃 구간과 이어 붙이는 방식으로는 그것을 끌어올리지 못했다(35클립 0.818, 기준 (다) 0.816보다 +0.003, 문턱 +0.03). 조정용 자료에서 잰 값이고 판정은 조율 세션이 한다. 수치와 해석은 [`results.md`](results.md), 실행 전 기준은 [`PREREG.md`](PREREG.md).

## 1. 무엇을 했나

1. 마디 `1-바`의 방식 (다)(구간 자유 답으로 영상 목록을 만들고 그 목록에서 고르기)를 바탕으로, 고르기 단계에서 목록의 이름마다 답 글자 확률을 잰다(포드, `pod/read_topk.py`).
2. **1단계(천장):** 확률 1등이 Opus 교차 확인에서 "맞다"가 아닐 때 2~5등 안에 "맞다"가 있는 구간을 센다.
3. **2단계(이어 붙이기):** 이름을 바꿀 때 벌점 λ를 빼고 확률 로그의 합이 가장 큰 이름의 줄을 고른다(비터비). λ는 11편에서 고르고 35클립에 한 번 적용한다.

## 2. 파일

| 파일 | 내용 |
|---|---|
| `PREREG.md` | 실행 전 고정(커밋 `7d2f8773a2`) |
| `pod/read_topk.py`, `pod/start.sh`, `prompts_seq.json` | 포드 판독. 지시문은 1-바와 글자까지 같음 |
| `topk.py` | 받기·확인·Opus 호출·1단계·2단계 채점 |
| `diag.py` → `diag.json` | 보조 집계(판정에 쓰지 않음, 새 호출 없음) |
| `check.json` | 판독 확인(탐욕 답 1-바와 일치, 앞부분 토큰 불일치 0) |
| `stage1.json`, `lambda.json`, `stage2.json` | 1단계 천장, 고른 벌점, 2단계 값과 판정 |
| `results.md` | 결과와 해석 |

잠가 두었던 35클립의 사진과 구간별 이름 글자는 저장소에 넣지 않았다(집계만).

## 3. 다시 내기

실험 폴더에서 `WORK=<작업 폴더>`를 정하고 차례로 `python topk.py fetch` → `check` → `s1call` → `s1score` → `s2call11` → `s2pick` → `s2call35` → `s2score`. Opus 답은 `WORK/judge/`에 쌓이고 같은 (클립, 구간, 이름)은 다시 부르지 않는다.

## 4. 작업 폴더(WORK) 구성 (저장소 밖)

| 경로 | 어디서 받나(볼륨 `f1fzlowvs2`) |
|---|---|
| `locked/jobs.json`, `locked/frames/1280/` | `s15p31e109-564-locked/out/jobs.json`, `frames_rep.tar` |
| `ek11/jobs.json`, `ek11/frames/1280/` | `s15p31e109-564-ingfix-seq/code/jobs_ek11.json`, `s15p31e109-524-ingr/frames5.tar` |
| `prior/verify_<마디>.jsonl` | `s15p31e109-564-{locked,ingfix,rerun,ingfix-seq,lora,selflist,svcinput}/judge/verify_opus.jsonl` |
| `prior/seq_r1/<자료>/` | `s15p31e109-564-ingfix-seq/out/runs/<자료>/r1/` |
| `out/main/` | `s15p31e109-564-topk/out/main/`(이 마디 판독) |
| `judge/` | 이 마디의 새 Opus 답. 볼륨 `s15p31e109-564-topk/judge/`에 올림 |

## 5. 환경

포드 `q48w6xoyqdsbzq`(EU-RO-1 RTX 4090, 시간당 0.89달러, 2026-11-12 10:58:55~11:22:46경, 스스로 삭제), vLLM 0.33.0, 모델 SHA-256 `57b692171ac1b0640ffa2fdb21a963cfd4eb72f1e8fca57fb9558e940846c843`(1-바가 합친 것과 같음). 채점 PC는 회사 PC, 공용 파이썬 환경 `C:/Users/SSAFY/.venvs/robotable-ml`. Opus 호출 363회(구독).
