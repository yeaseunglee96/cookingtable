# 새 외곽 변화 실행 결과의 검증 범위

`verify_border_change_predictions.py`는 생산 완료 이후에만 실행한다. 모든66112heldout 출력의 기존후보집합 포함·양수utility·간격·상한을 확인하고,주64+제한군448=512선택행의 각 고유 선택은 기존 독립 last-node/count DAG 최적값으로 검산한다. NetworkX cardinality matching으로512행의 TP/FP/FN을 다시 구하고 scalar P/R/F1·예측/정답 개수를 대조한다. 기존 W42 두 정책의64경계와 모든 원래 영상별 수치도 재현해야 한다. 이 검사에서 원래 라벨은 변경하지 않는다.

`verify_border_change_selection.py`는16528학습 순위행의 완전성,64선택의 최대값/동점 처리,16요약과 heldout집계의 일관성을 확인한다. 저장된 학습 표를 검산하는 범위이며 모든 바깥학습 질의의 특징/지표를 다시 독립 계산했다고 주장하지 않는다. heldout를 선택에 넣지 않는 생산 함수는 별도 단위검사와 코드로 확인한다.

구간은 기존 `verify_interval_matching.py`를 주폴더와 family_conditions 모두에 실행해64/448행을 독립 overlap/union 및 NetworkX maximum-weight matching으로 확인한다. 원본 표본/실패사례와 고정±3초·밀도/라벨빈도 결과도 별도로 필요하다. 자동 수치 검산은 행동 의미 분류의 정답이나 사람 검수 완료가 아니다. 아직 새 특징 감사/장면 검토/어댑터 연결/전체 search가 완료되지 않았으므로 이 문서는 실행 전 코드 준비 범위다.

원래451구간·419경계,주±1초F185%목표,최고52.37%·완료50회를 유지한다. 유료/새 모델 호출은0회다. 독립수치/표본 검토가 끝난 단위로 Git에 공유한다.
