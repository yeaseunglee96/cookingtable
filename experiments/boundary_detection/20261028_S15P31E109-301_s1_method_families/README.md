# S1 후보 검출 새 방법 계열 비교 (임베딩 외 21개)

Jira: [S15P31E109-301](https://ssafy.atlassian.net/browse/S15P31E109-301) · 상태: 완료, 제안(팀 결정 전) · 모델 API 호출 0회 · 보고서: [report/body.md](report/body.md) ([HTML](report/body.html))

임베딩(Gemma·CLIP)이 아닌 방식 21개를 기존 S1 최고 방법인 Gemma · KTS와 같은 조건으로 비교했다. 같은 조건이란 같은 영상, 같은 예산(분당 2·4·8개), 같은 일대일 매칭이다. 시험한 방식은 개입 감지(배경차분·피부색·YOLO 손·COCO 객체), 움직임 구조(광류 방향·회전·발산, 젓기 리듬), 통계 상태 모형(저수준 36차원 KTS·HMM·BOCPD), CLIP 제로샷 조리 상태, 순위 융합이다. 정답은 A Dataset 16편(개인 사람 검수)과 B 로보터블 정답 시트 15편(회사 제공)이다.

## 결과 한 줄

전체 F1은 Gemma · KTS를 넘는 방법이 없었다(분당 4개 ±3초 A 0.586 / B 0.656). 새 방법 최고는 저수준 · KTS로 A 0.517, B 0.635였다. 사건별로는 COCO 객체 변화가 불·예열을(0.62 / 0.79 대 Gemma 0.52 / 0.39), 광류 회전·발산이 B의 투입을(0.59 대 0.41) 더 잘 잡았다. 그래도 예산을 나눠 섞으면 전체 점수가 내려갔다(`combos_v1`, 사후 탐색).

## 폴더

| 경로 | 내용 |
|---|---|
| `config.yaml` | 채점 전에 고정한 설정. 후보 생성 시점 원본은 `runs/families_v1/config_at_candidates.yaml` |
| `common.py` | 정답 세트 로딩, s1bench `match`·`kts_boundaries`·`ranked_peaks` 재사용 |
| `extract.py` | 특징 추출. `low`는 CPU 4fps 저수준 36차원, `gpu`는 YOLO 손·COCO 2fps와 CLIP 1fps |
| `methods.py` | 라벨 없는 후보 생성 N01~N21 |
| `run.py` | `candidates`(후보 고정·run.json)와 `evaluate`(metrics·deltas·events·complement) |
| `combos.py` | Gemma · KTS + 사건 특화 방법 예산 나눠 섞기(사후 탐색) |
| `analyze.py` | 보고서 그림(`report/figures`)과 요약 표(`report/data`) |
| `runs/families_v1/` | 후보(`candidates/`), 지표, 부트스트랩 차이, 사건별 포착, 상보성, run.json |
| `runs/combos_v1/` | 섞기 조합 후보와 지표 |
| `cache/`, `weights/` | 특징 npz와 YOLO 가중치. Git 제외이며 다시 만들 수 있다(가중치 출처·해시는 보고서 9절) |

## 재현

보고서 9절 참조. 저장소 루트의 Dataset 원본(LFS)과 `video/0. */`의 시트 영상 4편(김치우동1·3, 필라프1·2)이 필요하다. 실행 환경은 conda `computer_vision`이다.
