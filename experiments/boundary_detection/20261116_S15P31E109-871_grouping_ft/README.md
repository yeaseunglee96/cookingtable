# 운영 27B 구간 묶기 추가 학습 (S15P31E109-871)

운영 판독 모델(793 학습 27B)은 사진 판독만 배워서, 판독 줄을 조리 단계로 묶을 때 서로 다른 작업을 한 단계로 합치는 일이 늘었다(S15P31E109-856). 이 폴더는 그 모델에 Sonnet이 만든 묶기 정답을 더 가르치고, 미리 정한 기준을 넘을 때만 운영 모델을 바꾸는 실험이다.

- 학습 전 기준: [PREREG.md](PREREG.md) (커밋 `d50e0591b8`)
- 결과: [results.md](results.md)
- Jira: [S15P31E109-871](https://ssafy.atlassian.net/browse/S15P31E109-871) · 관련 856(원인 분석), 793(운영 모델 학습), 850(운영 교체 절차), 731(Sonnet 묶기 정답)

## 파일

| 파일 | 하는 일 |
|---|---|
| `make_text_examples.py` | 731의 Sonnet 묶기·한국어 답 65클립으로 글 예제 130개를 만든다(`data/text_examples.json`). 평가 23편과 겹치면 멈춘다 |
| `pod/build_mix.py` | Pod 안에서 793 학습 자료 780개 중 판독 예제 130개(시드 20261116)를 골라 글 예제와 섞는다 |
| `pod/train_cont.py` | 793 LoRA를 불러 이어 학습하고 합친다(731 `train27.py`에 이어 학습 옵션만 더함) |
| `pod/fp8_convert.py` | 793과 같은 FP8 변환 |
| `pod/group_fixed.py` | 운영 모델의 23편 판독 로그를 그대로 넣고 묶기·한국어만 다시 돌린다 |
| `pod/start.sh` | Pod 전체 흐름(준비→학습→변환→평가→저장→스스로 삭제) |
| `launch.py`, `guard.py` | Pod 만들기, PC 쪽 예산 감시(정한 시각에 이 Pod만 삭제) |
| `watch.py`, `waitfor.py`, `catlog.py`, `s3io.py` | 볼륨 로그 보기·주고받기(키는 사용자 환경 변수, 출력 안 함) |
| `score871.py` | 856과 같은 묶기 지표, 793과 같은 판독 지표로 교체 기준을 판정 |

## 재현

1. `python make_text_examples.py data/text_examples.json`
2. `s3io.py putcode pod s15p31e109-871-grouping-ft/code`, `text_examples.json`, 793 run2 운영 판독 23편을 `fixed_readings/`로 올림
3. `python launch.py runs/<run>/pod.json` → `python guard.py <pod id> <deadline>`
4. 끝나면 볼륨 `s15p31e109-871-grouping-ft/out/`을 `runs/<run>/out/`으로 받고 `python score871.py runs/<run>`
5. run1에서 볼륨이 차 결과가 깨졌을 때: `START=start2.sh LIMIT_MIN=90 python launch.py runs/<run>/pod.json`(저장된 어댑터로 다시 합쳐 재평가, 결과는 `run2/run2.tar` 하나로 저장), `START=start3.sh LIMIT_MIN=50`(FP8 가중치만 볼륨에 저장·해시 대조). `pod/merge_adapter.py`가 어댑터 합치기를 한다.

## 결과 요약

학습 전 기준 8개 모두 통과(3인칭 16편 단계 안 같음 51.88%→58.44%, 경계 맞음 96.09%→97.05%, 재료 77.96%→75.99%로 허용 한계 근접). 운영 교체는 하지 않았다. 자세한 값·비용·교체 준비는 [results.md](results.md).
