# FLORA 원래 설정 · 사람 검수 16편 경계 측정

Jira: [S15P31E109-387](https://ssafy.atlassian.net/browse/S15P31E109-387) · 상태: **실행 준비 완료, GPU 실행 전** · 선행: S15P31E109-173(논문 검토), S15P31E109-182(1fps 실행, 장효준)

NVIDIA Flora-TempSeg를 학습 설정 그대로(Human 프로필, 4Hz·16초 창, 중앙 12초) Dataset 16편(73.5분)에 돌린다. 그리고 우리 S1 방법과 같은 채점(s1bench 일대일 매칭 ±1·2·3·5초)으로 비교한다. 결과가 좋으면 Qwen3.5-9B(Apache 2.0) 기반 자체 학습을 검토한다.

- 정답은 개인 사람 검수 라벨(human_reviewed_personal)이다. 16편은 모두 이전 S1 실험에서 개발에 쓴 자료다.
- FLORA 가중치는 NVIDIA OneWay Noncommercial License 3.3(연구·평가 목적만)을 따른다. 이 실험은 평가로만 쓰고, FLORA 출력을 서비스나 학습 라벨에 쓰지 않는다.
- -182(10/23)는 1fps·64초 창의 비원래 설정이었고 AI 초안과 비교했다. 이번이 원래 설정으로 사람 정답과 비교하는 첫 실행이다.

## 폴더

| 경로 | 내용 |
|---|---|
| `config.yaml` | 실행·채점 전에 고정한 설정(영상, 모델 revision, 프로필, 채점, 예산) |
| `prepare_input.py` | 16편 해시 확인(sha256 == OID)과 업로드용 입력 폴더 생성. 라벨은 읽지 않음 |
| `runs/inputs.json` | 16편 해시 확인 결과(모두 일치, 73.5분) |
| `pod/run.py` | -182 실행 파일(sha256 `5c92154e…`, 원격 브랜치 `data/S15P31E109-189-workstation-20261023` 커밋 `1405abb610`)에서 task·데이터 revision을 입력 manifest에서 읽도록 한 줄만 고침 |
| `pod/context_1fps.py`, `pod/resume_support.py` | -182 원본 그대로(4Hz 실행에서는 context_1fps를 쓰지 않지만 run.py가 해시를 기록함) |
| `pod/setup_and_run.sh` | Pod에서 설치 → 1편 시험 → 나머지 실행 → 결과 묶기. 실행 단계 3.5시간 자동 중단 |
| `score.py` | 채점. 라벨은 여기서만 읽는다. -301 채점 함수와 s1bench·-302 저장 후보를 재사용 |

## 실행 순서

```sh
# 1) 로컬: 입력 폴더 만들기 (LFS 원본이 있는 저장소에서, 약 8GB)
python prepare_input.py --repo <저장소> --out <입력 폴더>
# 2) 입력 폴더를 Pod 볼륨에 올린 뒤, Pod에서
DATA=/workspace/flora387-input bash pod/setup_and_run.sh
# 3) 결과 묶음(flora387-results.tar.gz)을 받아 풀고, 로컬에서
python score.py --results <풀어 둔 runs/human16_native> --run human16_native
```

## 채점 방법

- **FLORA 경계:** 구간 `start_s`·`end_s`를 합친 뒤, 0초와 영상 끝을 빼고 1초 안 중복을 하나로 합친다. `start_s`만 쓴 변형도 함께 낸다.
- **비교 대상:**
  - 같은 개수 무작위(200회)
  - s1bench 저장 후보 Gemma·KTS와 균일 간격
  - -302 IVN·Gemma·조합 후보(분당 2·4·8개)
- **주 지표:** FLORA의 pooled F1 ±3초.
- **차이 판정:** FLORA 밀도에 가장 가까운 예산과 분당 4개에서, 원본 묶음 부트스트랩 2,000회로 판정한다.
- **주의:** FLORA는 경계마다 점수가 없어 예산별로 상위 k개를 고를 수 없다. 그래서 밀도가 다른 방법과의 F1 차이에는 밀도 차이도 섞여 있다. 영상별 분당 경계 수와 과분할 비율을 같이 본다.

## 검증

`score.py` 경로 시험(실제 FLORA 결과 아님): -302 `ivn__kts` 분당 8개 후보를 FLORA 출력 형식(연속 구간)으로 바꿔 5편을 채점했다. 결과가 원래 `ivn__kts`와 같았다(TP 73, 예측 180, F1 0.5328). 시험 자료는 저장소에 넣지 않았다.

## 원래 앱과 다른 점

- 영상 길이·프레임 수 제한을 120초·7,200장에서 4시간·200만 장으로 늘렸다(-182와 같음). 16편은 107~431초다.
- 공개 앱은 120초 이하만 검증했다. 긴 영상 전체를 한 번에 넣는 것은 원래 앱과 다르다.
