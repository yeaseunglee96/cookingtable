# 마디 1-카: 조정에 쓰지 않은 사람 라벨 영상으로 재료 읽기 방식 셋 재기 (S15P31E109-697)

**한 줄 결론:** 사람 라벨 영상에서 후보(Opus가 2B 후보 다섯 개 가운데 고르기)는 3인칭 위주 16편에서 기준 방식보다 +0.038 높았다. 그러나 "지금"(2B 서빙 후보)보다 0.021 낮아 채택 조건 ②(+0.10)를 못 지켰다. 1인칭 7편에서는 기준 방식과 거의 같았다(−0.0099). 수치와 해석은 [`results.md`](results.md), 실행 전 기준은 [`PREREG.md`](PREREG.md)에 있다.

## 파일

| 파일 | 내용 |
|---|---|
| `PREREG.md`, `name_table.json` | 실행 전 고정(커밋 `736ae8c39e`). 이름 맞추기 표는 사람 단계 이름(`stage_names.txt`)만 보고 썼다 |
| `collect_labels.py` → `labels.json` | 사람 라벨 23편(37건)과 영상 OID·출처 모음 |
| `pod/` | 포드 코드. `start.sh`(첫 포드), `start2.sh`(사진 단계 고친 뒤 이어 받은 둘째 포드), `prep_holdout.py`(구간·사진), `read_holdout.py`(기준 방식·후보 선택지), `read_now.py`("지금") |
| `holdout.py` | 받기·확인·Opus 고르기·채점·사례 뽑기 |
| `check.json`, `score.json`, `extra.json`, `cases.json` | 판독 확인, 값, 고친·망친 수, 직접 본 사례 20개 |
| `runs/` | 방식별 초 단위 이름(`*_per_second.json`)과 구간별 이름·선택지(`segment_names.json`) |

## 다시 내기

1. 볼륨에 영상을 올린다(`labels.json`의 OID로 LFS를 좁혀 받아 `s15p31e109-697-holdout/videos/<영상 id>.mp4`). `pod/`의 파일과 `labels.json`을 `s15p31e109-697-holdout/code/`에 올린다.
2. 포드 명령 `bash /workspace/s15p31e109-697-holdout/code/start.sh`로 RTX 4090 포드(EU-RO-1, 볼륨 연결)를 연다.
3. 실험 폴더에서 `WORK=<작업 폴더>`를 정하고 `python holdout.py fetch` → `check` → `pickcall` → `score` → `cases` → `runs`를 차례로 돌린다. Opus 답은 `WORK/judge/`에 쌓이고, 끝난 구간은 다시 부르지 않는다. 이번 답은 볼륨 `s15p31e109-697-holdout/judge/`에 있다.

## 환경

- 포드: RTX 4090, vLLM 0.33.0, torch 2.14.0, transformers 5.20.2.
- 채점 PC: 집 PC, 공용 파이썬 `C:/Users/rlead/.venvs/robotable-ml`.
