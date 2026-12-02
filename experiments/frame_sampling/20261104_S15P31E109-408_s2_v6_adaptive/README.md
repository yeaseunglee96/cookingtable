# S15P31E109-408 · 초별 판독에서 S2 사진 간격과 변화 집중 배치 비교

-376의 초별 판독(사진마다 동작·대상·설명을 받는 판독, `prompt_v6.txt`)과 경계 내기를 그대로 쓰고, AI100 test 37클립의 120초 이후에서 1·2·3초 간격과 변화 집중(화면 변화가 큰 곳에 사진을 몰아 보내기, 코드 이름 I3a2F)을 비교했다.

- 보고서: [report/body.html](report/body.html) (원고 `report/body.md`)
- 사전 등록: [preregistration.md](preregistration.md) — dev 시범 뒤, test 판독 전 커밋 `7998f9db39`
- 결과: `runs/test/score/{summary.csv, cost.csv, verdict.json}`, 사후 분석 `report/posthoc.txt`

## 결과 (test, ±3초, k = 정답 수)

| 판정 | 차이 (95% 구간) |
|---|---|
| H1 변화 집중 − 같은 장수 간격: 구별 안 됨 | +0.025 (+0.000 ~ +0.048) |
| H2a 2초 − 1초: 기준 미달 | −0.020 (−0.049 ~ +0.008) |
| H2b 3초 − 1초: 유지 | +0.021 (−0.003 ~ +0.049) |

제안(팀 결정 전): 초별 판독의 S2 기본안은 3초 간격(사진 33.5%, 1초 대비 입력 토큰 −65%). 보고서 이름과 코드 이름의 대응은 보고서 9절에 있다.

## 파일

| 파일 | 역할 |
|---|---|
| `coverage_v6.py` | 호출 0 커버리지 |
| `rescore_399.py` | -399 test 판독을 -376 경계 내기로 다시 채점(호출 0) |
| `prepare_frames.py` | 120초 넘는 클립의 448px 사진 추출(`cache/`, 커밋 안 함) |
| `select.py` | 조건별 보낼 초(`selections/`) |
| `read_v6.py` | Luna 초별 판독(`runs/<run>/<clip>/<cond>/`) |
| `score.py` | 채점과 판정 |
| `report/` | 보고서, 그림, 사후 분석 |

재현 명령은 보고서 9절에 있다. 정답은 AI100 `labels.ai.csv`(Gemini 생성, 개별 플래그 `reviewed:false`)이다.
