# S1 인코더 후보 AI100 확인 평가

Jira: [S15P31E109-314](https://ssafy.atlassian.net/browse/S15P31E109-314) · 상태: 결과 기록(제안, 팀 결정 전) · 모델 API 호출 0회 · 선행: S15P31E109-302(후보 선정), S15P31E109-301(채점 함수)

S15P31E109-302에서 A(사람 검수 16편)·B(회사 시트 13편) 결과를 본 뒤 고른 두 후보를 설정 그대로 고정했다. 그리고 고를 때 쓰지 않은 AI100 클립 129개(원본 100개)에서 S1 기준 Gemma · KTS와 한 번 비교한다.

- H1: Gemma + IVN + PE-Core 이어 붙이기 · 창 변화 3초
- H2: IVN · 창 변화 2초

정답은 각 클립의 `labels.ai.csv`(미검수 AI 참조, reviewed:false)다. 2026-10-26 사용자의 AI100 입력 승인([ai100_input_policy.json](../../../docs/handoffs/20261026_S15P31E109-198_coordination_v2/ai100_input_policy.json))에 따라 평가에 쓰며, 사람 정답이나 팀 합의본으로 부르지 않는다.

## 결과 한 줄

두 후보 모두 Gemma · KTS와 차이를 확인하지 못했다(분당 4개 ±3초 F1 기준 0.574, H1 0.562 Δ −0.012 (−0.033 ~ +0.010), H2 0.566 Δ −0.008 (−0.035 ~ +0.023), 129클립·채점 경계 835개). S1 기본값은 Gemma · KTS 유지를 제안한다. 보고서: [report/body.md](report/body.md) · [body.html](report/body.html)

## 폴더

| 경로 | 내용 |
|---|---|
| `config.yaml` | 특징 추출·채점 전에 고정한 설정(데이터·마스크·방법·판정 기준) |
| `ai100.py` | 클립 목록, 알 수 없음 구간 마스크, 정답 읽기(정답은 `references()`에서만 읽음) |
| `extract_ai100.py` | 영상 해시 확인(`verify`), Gemma · IVN · PE-Core 특징 추출. 앞 120초 사용(`config_v2.yaml`, 원 설정 300초) |
| `parity_gemma.py` | 이 폴더의 Gemma 추출기와 s1bench 저장 특징(-302 기준) 일치 확인 |
| `run.py` | 후보 생성(`candidates`)과 채점(`evaluate`). 분할은 -302 `run_enc.decode`, 채점은 -301 `run.py` 함수 재사용 |
| `runs/inputs.json` | 129개 영상 sha256 == clip_sha256 확인 결과 |
| `runs/extract_log.jsonl` | 인코더별 클립별 추출 시간 |
| `config_v2.yaml` | 사용 길이만 120초로 바꾼 사전 고정 설정 v2(채점 전) |
| `analyze.py` | 보고서 그림·표 생성 |
| `runs/ai100_v2/` | 후보(`candidates/`), `run.json`(코드 해시), `metrics.csv`, `deltas.csv`, `per_clip_b4_t3.csv`, `summary.json` |
| `report/` | P 양식 보고서 원고 `body.md`, `body.html`, `figures/`(SVG), `data/` |
| `cache/` | 특징 npz. Git 제외, 다시 만들 수 있음 |

## 재현

```sh
# 영상은 Git LFS 원본이 있는 작업 트리에서 읽는다(AI100_MEDIA_ROOT, 기본 C:\Users\SSAFY\ssafy\S15P31E109)
python extract_ai100.py verify
python extract_ai100.py gemma ivn        # transformers 5.20.2 · sentence-transformers 6.2.0 환경
python extract_ai100.py pecore           # timm 1.0.20 · huggingface-hub 0.x 환경(timm 1.0.20 은 hub 2.x 와 맞지 않음)
python run.py candidates --run ai100_v2
python run.py evaluate --run ai100_v2
python analyze.py --run ai100_v2
```

### IVN 배치 크기 변경(2026-11-02, 채점 전)

10월 30일 IVN 추출은 영상 1초당 약 18.5초가 걸렸고, 11/129클립에서 실행 창이 닫혀 중단됐다(`window-CLOSE event`). 원인은 원 실험 기본값 `features(batch=4)`였다. 이 PC의 RTX 4050 Laptop(6GB)에서는 최대 VRAM이 5.29GB까지 올라 공유 메모리로 넘쳤다.

이미 batch 4로 뽑은 13초 클립(`152a518d212d`)을 batch별로 다시 뽑아 기존 캐시와 비교했다.

| batch | 영상 1초당 | 최대 VRAM | 기존 batch 4 값과 차이 |
|---|---:|---:|---|
| 1 | 0.64초 | 1.80GB | 행별 최소 코사인 1.000000, 최대 절대 차 4.6e-2 |
| 2 | 0.65초 | 2.96GB | 행별 최소 코사인 1.000000, 최대 절대 차 4.8e-2 |
| 4 | 5.19초 | 5.29GB | 동일 |

차이는 FP16 배치 구성에 따른 반올림 수준이다. 그래서 남은 118클립은 `--ivn-batch 2`로 뽑고, 앞서 batch 4로 뽑은 11클립은 그대로 둔다. 모델·리비전·전처리·창 규칙은 바꾸지 않았다. 클립별 batch 값은 `runs/extract_log.jsonl`의 `batch` 필드에 남긴다(필드가 없는 IVN 줄은 batch 4).

```sh
python extract_ai100.py repair ivn --ivn-batch 2
```

모델 가중치는 고정 리비전 파일을 HTTP 구간 요청으로 받아 LFS sha256까지 확인한 로컬 폴더(`C:\Users\SSAFY\models`)에서 읽는다. 허브 기본 전송이 중간에 멈춰 S15P31E109-134와 같은 방식을 썼다.
