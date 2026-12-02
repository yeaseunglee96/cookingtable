# S1 고정 입력 교차평가

S15P31E109-105. 기존 S15P31E109-91의 group-OOF 점수와 고지혁 공유 S1 후보를 공통 32편·419개 경계에서 CPU로 평가한다. 원본 라벨·영상·기존 결과는 수정하지 않는다. 산출물은 로컬 미커밋 상태다.

방법론 담당의 `contract/protocol.json`과 `contract/cohort.json` SHA256이 `config.json`에 고정된 뒤 실행한다.

```powershell
python experiments/boundary_detection/20261020_S15P31E109-105_s1_cross_benchmark/run.py --run 20261020_cpu_cross_v1
```

Python과 NumPy가 필요하다. 실행 시 저장된 Git 객체와 기존 점수·특징 파일을 읽는다. GPU·torch·외부 모델 모듈은 가져오지 않는다. 새 학습, 모델 호출, 다운로드, 원본 영상 디코딩은 수행하지 않는다.

주비교는 기존 `train_v2.order_frames`의 관측 프레임 순서를 유지한다. 진단 `center_adapter`는 같은 국소 극대값 우선 순위에서 관측쌍으로 확장하기 전 중심점만 사용한다. 두 조건은 측정 전에 분리 고정하며 결과를 섞지 않는다. 각 순서의 영상 내부 시각을 유지한 채 분당 2·4·8개 prefix를 선택한다. 후보 F1 목적에 맞춘 NMS·튜닝은 하지 않는다.

매칭은 pinned s1bench의 최대 일대일 매칭 수, 그다음 최소 총오차 규칙을 그대로 사용한다. ±0.5·1·3·5초에 pooled P/R/F1, 영상별 macro F1, 매칭 MAE와 실제 후보 수를 기록한다. 다섯 기준선은 저장 후보를 같은 코드로 재평가하고 원본 60개 행의 집계값·반올림 지표와 비교한다. 원본 selector와 matcher 함수만 AST로 추출하므로 모델/GPU import 없이 원본 함수 본문을 실행한다.

`source_snapshot/<run>/`은 실행 코드·설정·계약·입력 후보·OOF 점수·분할 영수증과 시각 격자를 보존한다. `runs/<run>/`에 원시 후보, 영상별 표, 요약, OOF/기준선 검증, 실행 영수증, 보고서를 저장한다. 실패는 같은 run의 `failure.json`으로 보존하고 재실행에는 새 run ID를 사용한다.

기존 모델은 A 관측 기회에 맞춰 학습·선택되었다. 이번 경계 F1은 의미 인식·구간 IoU·미관측 최종 평가나 제품 전체 지연을 뜻하지 않는다. CPU 평가 시간에는 과거 특징 추출·학습·모델 추론 비용이 포함되지 않는다.

실제 실행은 [CPU 교차평가 보고서](runs/20261020_cpu_cross_v1/report.md)에 있다. 15조건·180집계·5,760개 영상별 조건을 계산했고 기준선 60행이 원본과 일치했다. 방법론 담당의 [독립 검증](contract/20261020_cpu_cross_v1_independent_validation.json)과 조율 담당의 [별도 검증](validation/cross_hungarian.json)에서도 후보·매칭·집계가 일치했다.

별도 [실제 가중치 CPU smoke](runs/20261020_cpu_weight_smoke_v1/report.md)는 8개 OOF 가중치 로드와 32편 추론을 완료했다. 후보 192개 목록은 원본과 같지만, CPU 재계산 점수의 최대 절대차 `0.00061953`이 사전 허용오차 `atol=1e-5, rtol=0`을 초과해 이 smoke 검사는 **실패**로 보존했다. 수치 차이의 원인은 미확정이다. 기존 교차평가 점수·후보·계약은 변경하지 않았다.
