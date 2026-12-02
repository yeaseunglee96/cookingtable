# 소형 VLM 첫 진단 (S15P31E109-435)

## 지금까지의 보고서 (2026-11-06 갱신)

가장 최근 결론: **Luna 1초 라벨로 LoRA를 한 번 학습한 2B가 자세한 경계에서 기존 경로 수준에 도달했다(dev F1 0.468→0.683, final 0.482→0.700, Luna 참조 기준).** S4 레시피 단계는 Luna로 묶을 때 학습 전보다 낫지만(±5초 0.375 대 0.293) 현재 경로(0.443)에는 못 미친다. 2B 서버 묶기가 남은 병목이다. 모든 참조는 Luna AI 라벨이며 사람 확인 전이다.

| 날짜·폴더 | 질문 | 한 줄 결론 | Jira |
|---|---|---|---|
| [day2_probe](day2_probe/README.md) | 생성 속도는 무엇에 묶이나 | IO가 아니라 HF 토큰당 실행 비용. vLLM으로 약 48배 | 435 |
| [day2_quant](day2_quant/README.md) | 양자화별 속도·일치 | 글자 일치는 잡음 바닥보다 낮지만 품질은 확인 카드로 따로 | 435 |
| [day3_serving](day3_serving/README.md) | 서빙 카드 비교 | 4090 FP8 분당 624창, 영상 1시간당 약 0.0036달러 | 474·479 |
| [day4_e2e](day4_e2e/README.md) | S4까지 전체 경로 | 2B 서버 경로 0.160, 현재 경로 0.299(±2초). EG2는 손해 아님 | 483 |
| [day5_prompt](day5_prompt/README.md) | 지시문·창 길이·장 수 | 지시문 효과 없음, 4장 창 recall↑, 32·64장은 붕괴 | 483 |
| [day6_overlap](day6_overlap/README.md) | 4장 겹쳐 읽기 | 사진 번호 0부터 문제로 등록 기준 불통과 | 483 |
| [day7_overlap_id](day7_overlap_id/README.md) | 번호 고친 재시험 | 새 표본에서 통과, 근거는 약함 | 483 |
| [day8_gates](day8_gates/README.md) | 증류 전 관문 T0~T6 | 6개 통과·T2 부분 통과, 재판독 흔들림 F1 0.03~0.06 | 494 |
| [day9_quant](day9_quant/README.md) | 2B·27B 양자화(다른 세션) | 2B FP8 비열등 아님, 27B는 Int4가 BF16보다 나음 | 483 |
| [day9_lora](day9_lora/README.md) | 2B LoRA 증류 1회 | dev·final 모두 F1 +0.21 이상, precision도 상승 | 494 |
| [day10_s4](day10_s4/README.md) | LoRA 판독을 S4까지 | Luna 묶기 +0.082(±5초), 2B 서버 묶기는 LoRA 로그에서 실패 | 494 |

---

> **상태: 1일차 판독 완료(형식·시간), 품질 확인 카드 전.** 실행 계약과 비교 규칙은 `preregistration.md`에 있다. 계획서는 S15P31E109-427 v2(Draft MR !364)이다.
>
> **1일차 보고서:** [report/day1_report.md](report/day1_report.md) ([웹 문서](report/day1_report.html))
> - 2B: 382창 중 형식 실패 8창(2.1%), 창당 p50 10.8초, 판독 시간은 영상 길이의 0.46배
> - 0.8B: 형식 실패 159창(41.6%), 재시도로 회복 0창, 전체 시간은 2B보다 김
> - 품질은 재지 않았다. 집계는 `runs/day1_summary.json`(`analyze_day1.py`)에 있다.

| 항목 | 내용 |
|---|---|
| 작성 | 장효준(에이전트 작성, Claude Code) · 2026-11-05 |
| Jira | S15P31E109-435 (Epic S15P31E109-5 [S3] VLM 판독, Story S15P31E109-39) |
| 자료 | AI100 개발 10클립(402와 같음, 7개가 408 시험과 겹쳐 개발용으로만 씀) |
| 정답 성격 | 정답 없음. 화면 근거 확인 카드만 씀(AI100 라벨은 사람 검수 아님) |
| 장소 | 이 PC(RTX 4050, 참고용 시간) · Runpod(Codex 실행, 초기 상한 17.30달러) |

## 재현

```bash
C:/Users/SSAFY/.venvs/robotable-ml/Scripts/python vlm_read.py --model 0.8B --run smoke_08b --clips ai100-499881c091ea --limit-windows 3
C:/Users/SSAFY/.venvs/robotable-ml/Scripts/python vlm_read.py --model 2B --run local_2b
```
