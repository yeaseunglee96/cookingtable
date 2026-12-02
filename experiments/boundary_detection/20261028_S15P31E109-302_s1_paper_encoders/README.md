# S1 논문 기반 인코더 비교 (SigLIP 2 · PE-Core · V-JEPA 2 · InternVideo-Next)

Jira: [S15P31E109-302](https://ssafy.atlassian.net/browse/S15P31E109-302) · 상태: 완료, 제안(팀 결정 전) · 모델 API 호출 0회 · 보고서: [report/body.md](report/body.md) ([HTML](report/body.html))

2024~2026년 논문(STITCH, Perception Encoder, SigLIP 2, V-JEPA 2, ASOT 등)을 조사했다. 그중 받을 수 있는 인코더 4종을 Gemma 대신 넣고, 같은 분할기(KTS, 창 변화 2·3초)로 S1 후보를 만들었다. 비교 기준은 Gemma · KTS이고, 정답은 A Dataset 16편과 B 로보터블 시트 13편이다.

## 결과 한 줄

두 세트 모두에서 Gemma · KTS를 확실히 넘은 인코더는 없었다. IVN 창 변화는 B에서만 앞섰다(+0.03~+0.06). PE-Core 창 변화 3초는 A 점추정이 가장 높았다(+0.041, 미확정). 사후 탐색으로 Gemma + IVN + PE-Core 이어 붙이기 · 창 변화 3초를 시험했더니 A +0.055(확정), B +0.026(미확정)이었다. 새 영상에서 확인이 필요하다. ASOT(CVPR 2024)를 논문 식으로 다시 구현해 학습 없이 붙인 별도 run은 모든 인코더·설정에서 Gemma · KTS보다 뒤졌다(A −0.07 ~ −0.16, B −0.06 ~ −0.17).

## 폴더

| 경로 | 내용 |
|---|---|
| `config.yaml` | 채점 전 고정 설정(인코더·분할기·미실행 항목과 이유) |
| `extract_encoders.py` | SigLIP 2 · PE-Core(1fps 프레임), V-JEPA 2(초마다 4초 창) 특징 추출 |
| `run_enc.py` | 후보 생성(`candidates`)과 채점(`evaluate`). 채점 함수는 `../20261028_S15P31E109-301_s1_method_families/run.py` 재사용 |
| `combo_enc.py` | 인코더 이어 붙이기(사후 탐색) |
| `analyze_enc.py` | 그림(`report/figures`)·표(`report/data`) |
| `config_asot.yaml`, `asot_own.py`, `run_asot.py`, `analyze_asot.py` | ASOT 사전 고정 설정, 논문 식 numpy 재구현(공식 코드 미실행), 후보 생성, 그림 |
| `runs/asot_v2/` | ASOT 후보·채점. `runs/asot_v1/`은 수치 오류로 채점하지 않은 후보(보고서 10절) |
| `runs/enc_v2/`, `runs/combo_v2/` | 후보·지표·부트스트랩 차이·사건별 포착 |
| `runs/*_ivn_partial/` | IVN 특징 위치 오류가 있던 첫 실행(보존, 보고서 10절) |
| `runs/extract_log.jsonl` | 인코더별 영상별 추출 시간 |
| `cache/` | 인코더 특징 npz. Git 제외, 다시 만들 수 있음 |

## 재현

보고서 9절 참조. transformers 4.56.2와 timm 1.0.20이 필요하다(V-JEPA 2·PE-Core). 팀 공용 `computer_vision` 환경을 바꾸지 않으려고 이번에는 `--system-site-packages` 가상환경에 두 패키지만 새 버전으로 설치했다.
