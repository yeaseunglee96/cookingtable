# 89개 오류의 원본 영상 관찰

각 제목의 영상 ID는 OID 앞 12자리다. 전체 OID·라벨 경로·검수 JSON 경로·점수·매칭 모호성은 cases.json에 있다. 아래는 에이전트가 원본 영상의 샘플 프레임을 직접 확인한 관찰이다. 전체 영상을 사람이 다시 검수했다는 의미가 아니다. 라벨은 수정하지 않았다.

## FN01 · 186b1f42f355 · 142.500초

**실제 변화가 있지만 낮은 점수** — 142.5초에 손·숟가락 움직임과 김이 보이나 조미료·채소 정체는 판별하기 어렵다.

기준 라벨: Season the rice and finish with greens. 전체 OID: `186b1f42f355da727da479772dc2b20c334b614cd18f05720b57ffdaed9877b6`.

라벨: `Dataset/annotations/sha256-186b1f42f355/labels_장효준.csv` / 검수: `Dataset/annotations/sha256-186b1f42f355/labels_장효준.json`.

![FN01 원본 전후 프레임](C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109/experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/runs/baseline_audit/individual/FN01.jpg)

## FN02 · 186b1f42f355 · 226.000초

**사람 단계 시작과 시각 단서의 시점 차이** — 224~228초에도 볶고 있다. 용기로 옮기는 명확한 장면은 234초 부근으로 사람 단계 시작 226초보다 늦다.

기준 라벨: Serve the fried rice in containers. 전체 OID: `186b1f42f355da727da479772dc2b20c334b614cd18f05720b57ffdaed9877b6`.

라벨: `Dataset/annotations/sha256-186b1f42f355/labels_장효준.csv` / 검수: `Dataset/annotations/sha256-186b1f42f355/labels_장효준.json`.

![FN02 원본 전후 프레임](C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109/experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/runs/baseline_audit/individual/FN02.jpg)

## FN03 · 714664eea0a8 · 2.288초

**사람 단계 시작과 시각 단서의 시점 차이** — 2.788초 무렵 검은 알갱이가 나타나고 3~4초에 추가 투입된다. 선택 경계 6초는 늦다.

기준 라벨: Add peppercorns. 전체 OID: `714664eea0a8de3b8686b6e2877418079753c187d104798cda96c901fe1409a7`.

라벨: `Dataset/annotations/sha256-714664eea0a8/labels_고지혁.csv` / 검수: `Dataset/annotations/sha256-714664eea0a8/labels_고지혁.json`.

![FN03 원본 전후 프레임](C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109/experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/runs/baseline_audit/individual/FN03.jpg)

## FN04 · 714664eea0a8 · 8.566초

**시각 변화가 작은 전환 또는 장면** — 6.566~10.566초 고기가 끓으며 놓여 있다. 조리 시작은 큰 물체 변화가 없는 전환이다.

기준 라벨: Stir-fry the chicken. 전체 OID: `714664eea0a8de3b8686b6e2877418079753c187d104798cda96c901fe1409a7`.

라벨: `Dataset/annotations/sha256-714664eea0a8/labels_고지혁.csv` / 검수: `Dataset/annotations/sha256-714664eea0a8/labels_고지혁.json`.

![FN04 원본 전후 프레임](C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109/experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/runs/baseline_audit/individual/FN04.jpg)

## FN05 · cd3537d8be76 · 52.500초

**사람 단계 시작과 시각 단서의 시점 차이** — 52.5초까지 계란·채소가 보이고 53.5초 이후 그릇이 접근한다. 명확한 투입은 58초 부근이다.

기준 라벨: Add the diced ingredients and meat. 전체 OID: `cd3537d8be76279472851d3ccd801defc459508c57b61d58037713f23a42155d`.

라벨: `Dataset/annotations/sha256-cd3537d8be76/labels_박재현.csv` / 검수: `Dataset/annotations/sha256-cd3537d8be76/labels_박재현.json`.

![FN05 원본 전후 프레임](C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109/experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/runs/baseline_audit/individual/FN05.jpg)

## FN06 · cd3537d8be76 · 243.000초

**시각 변화가 작은 전환 또는 장면** — 241~245초 이미 빈 팬을 긁는 동작이 이어져 243초 자체는 구별하기 어렵다.

기준 라벨: Clear the wok after serving. 전체 OID: `cd3537d8be76279472851d3ccd801defc459508c57b61d58037713f23a42155d`.

라벨: `Dataset/annotations/sha256-cd3537d8be76/labels_박재현.csv` / 검수: `Dataset/annotations/sha256-cd3537d8be76/labels_박재현.json`.

![FN06 원본 전후 프레임](C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109/experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/runs/baseline_audit/individual/FN06.jpg)

## FN07 · e278c5b57242 · 1.000초

**시각 변화가 작은 전환 또는 장면** — 빈 팬 옆에서 0.5~2초에 손이 화구 조절부로 접근한다. 팬 내용물 변화는 작다.

기준 라벨: Heating pan. 전체 OID: `e278c5b572428bc325fed2231cf7f8faa7dedf3d450113aa5808789ee6f02cc2`.

라벨: `Dataset/annotations/sha256-e278c5b57242/labels_진미리.csv` / 검수: `Dataset/annotations/sha256-e278c5b57242/labels_진미리.json`.

![FN07 원본 전후 프레임](C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109/experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/runs/baseline_audit/individual/FN07.jpg)

## FN08 · e278c5b57242 · 6.000초

**시각 변화가 작은 전환 또는 장면** — 4초에 기름이 이미 보이며 6~8초 퍼진다. 선택된 4초와 사람의 가열 단계 6초가 다르다.

기준 라벨: Heating oil. 전체 OID: `e278c5b572428bc325fed2231cf7f8faa7dedf3d450113aa5808789ee6f02cc2`.

라벨: `Dataset/annotations/sha256-e278c5b57242/labels_진미리.csv` / 검수: `Dataset/annotations/sha256-e278c5b57242/labels_진미리.json`.

![FN08 원본 전후 프레임](C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109/experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/runs/baseline_audit/individual/FN08.jpg)

## FN09 · e278c5b57242 · 42.000초

**인접 정답 간 일대일 할당 경쟁** — 41초 양파 투입 후 손이 물러나고 42초에 팬이 조용해진다. 41초 예측이 인접 참조와 경쟁한다.

기준 라벨: Leaving to cook. 전체 OID: `e278c5b572428bc325fed2231cf7f8faa7dedf3d450113aa5808789ee6f02cc2`.

라벨: `Dataset/annotations/sha256-e278c5b57242/labels_진미리.csv` / 검수: `Dataset/annotations/sha256-e278c5b57242/labels_진미리.json`.

![FN09 원본 전후 프레임](C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109/experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/runs/baseline_audit/individual/FN09.jpg)

## FN10 · e278c5b57242 · 48.000초

**인접 정답 간 일대일 할당 경쟁** — 47.5~48.5초 양파·손 움직임 뒤 손이 물러난다. 49초 예측이 인접 참조와 경쟁한다.

기준 라벨: Adding onions. 전체 OID: `e278c5b572428bc325fed2231cf7f8faa7dedf3d450113aa5808789ee6f02cc2`.

라벨: `Dataset/annotations/sha256-e278c5b57242/labels_진미리.csv` / 검수: `Dataset/annotations/sha256-e278c5b57242/labels_진미리.json`.

![FN10 원본 전후 프레임](C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109/experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/runs/baseline_audit/individual/FN10.jpg)

## FN11 · e278c5b57242 · 118.000초

**사람 단계 시작과 시각 단서의 시점 차이** — 116~117.5초 고기 투입 뒤 118~120초 섞기 시작이다. 선택된 116초는 조리 단계보다 빠르다.

기준 라벨: Cooking meat and vegetables. 전체 OID: `e278c5b572428bc325fed2231cf7f8faa7dedf3d450113aa5808789ee6f02cc2`.

라벨: `Dataset/annotations/sha256-e278c5b57242/labels_진미리.csv` / 검수: `Dataset/annotations/sha256-e278c5b57242/labels_진미리.json`.

![FN11 원본 전후 프레임](C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109/experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/runs/baseline_audit/individual/FN11.jpg)

## FN12 · e278c5b57242 · 173.000초

**인접 정답 간 일대일 할당 경쟁** — 171~172초 버섯 투입 뒤 173초부터 잠시 놓여 있다. 172초 예측이 인접 참조와 경쟁한다.

기준 라벨: Cooking beef and vegetables. 전체 OID: `e278c5b572428bc325fed2231cf7f8faa7dedf3d450113aa5808789ee6f02cc2`.

라벨: `Dataset/annotations/sha256-e278c5b57242/labels_진미리.csv` / 검수: `Dataset/annotations/sha256-e278c5b57242/labels_진미리.json`.

![FN12 원본 전후 프레임](C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109/experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/runs/baseline_audit/individual/FN12.jpg)

## FN13 · f8e7f7b814e3 · 41.500초

**사람 단계 시작과 시각 단서의 시점 차이** — 42~43.5초 그릇이 접근하고 44~46초 음식이 들어간다. 참조 41.5초보다 명확한 단서가 늦다.

기준 라벨: Add the diced meat and combine the mixture. 전체 OID: `f8e7f7b814e3d617e4c372817837935d4dabfc4bce39ca6e15fc71ce2994b772`.

라벨: `Dataset/annotations/sha256-f8e7f7b814e3/labels_박재현.csv` / 검수: `Dataset/annotations/sha256-f8e7f7b814e3/labels_박재현.json`.

![FN13 원본 전후 프레임](C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109/experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/runs/baseline_audit/individual/FN13.jpg)

## FN14 · f8e7f7b814e3 · 69.500초

**실제 변화가 있지만 낮은 점수** — 69~70초 쌀 용기가 보이고 70.5초 흰 쌀 더미가 생긴다. 실제 변화에도 경계 점수가 낮다.

기준 라벨: Add rice and stir-fry. 전체 OID: `f8e7f7b814e3d617e4c372817837935d4dabfc4bce39ca6e15fc71ce2994b772`.

라벨: `Dataset/annotations/sha256-f8e7f7b814e3/labels_박재현.csv` / 검수: `Dataset/annotations/sha256-f8e7f7b814e3/labels_박재현.json`.

![FN14 원본 전후 프레임](C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109/experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/runs/baseline_audit/individual/FN14.jpg)

## FN15 · f8e7f7b814e3 · 115.500초

**실제 변화가 있지만 낮은 점수** — 113.5~114.5초 김이 중심을 가리고 115~117초 손·작은 그릇이 보인다. 조미료 정체는 불확실하다.

기준 라벨: Add seasoning and stir-fry the rice. 전체 OID: `f8e7f7b814e3d617e4c372817837935d4dabfc4bce39ca6e15fc71ce2994b772`.

라벨: `Dataset/annotations/sha256-f8e7f7b814e3/labels_박재현.csv` / 검수: `Dataset/annotations/sha256-f8e7f7b814e3/labels_박재현.json`.

![FN15 원본 전후 프레임](C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109/experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/runs/baseline_audit/individual/FN15.jpg)

## FN16 · f8e7f7b814e3 · 145.500초

**실제 변화가 있지만 낮은 점수** — 145.5초 그릇과 조각이 접근하고 146~147.5초 투입된다. 실제 변화에도 점수가 낮다.

기준 라벨: Add the sliced pieces and combine. 전체 OID: `f8e7f7b814e3d617e4c372817837935d4dabfc4bce39ca6e15fc71ce2994b772`.

라벨: `Dataset/annotations/sha256-f8e7f7b814e3/labels_박재현.csv` / 검수: `Dataset/annotations/sha256-f8e7f7b814e3/labels_박재현.json`.

![FN16 원본 전후 프레임](C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109/experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/runs/baseline_audit/individual/FN16.jpg)

## FN17 · f8e7f7b814e3 · 244.500초

**시각 변화가 작은 전환 또는 장면** — 242.5~246.5초 빈 팬 긁기가 계속된다. 선택된 246초는 참조보다 1.5초 늦다.

기준 라벨: Clear the wok. 전체 OID: `f8e7f7b814e3d617e4c372817837935d4dabfc4bce39ca6e15fc71ce2994b772`.

라벨: `Dataset/annotations/sha256-f8e7f7b814e3/labels_박재현.csv` / 검수: `Dataset/annotations/sha256-f8e7f7b814e3/labels_박재현.json`.

![FN17 원본 전후 프레임](C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109/experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/runs/baseline_audit/individual/FN17.jpg)

## FP01 · 186b1f42f355 · 1.000초

**첫 단계 안의 추가 검출** — 빈 팬 준비와 숟가락·기름 취급이며 0초부터 시작한 첫 단계 안이다.

기준 라벨: Prepare and coat the wok. 전체 OID: `186b1f42f355da727da479772dc2b20c334b614cd18f05720b57ffdaed9877b6`.

라벨: `Dataset/annotations/sha256-186b1f42f355/labels_장효준.csv` / 검수: `Dataset/annotations/sha256-186b1f42f355/labels_장효준.json`.

![FP01 원본 전후 프레임](C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109/experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/runs/baseline_audit/individual/FP01.jpg)

## FP02 · 186b1f42f355 · 10.000초

**같은 사람 단계 안의 세부·반복 동작** — 계란을 깨서 넣는 동작이며 6~22.5초의 넓은 계란 투입 단계 안이다.

기준 라벨: Add eggs and scramble. 전체 OID: `186b1f42f355da727da479772dc2b20c334b614cd18f05720b57ffdaed9877b6`.

라벨: `Dataset/annotations/sha256-186b1f42f355/labels_장효준.csv` / 검수: `Dataset/annotations/sha256-186b1f42f355/labels_장효준.json`.

![FP02 원본 전후 프레임](C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109/experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/runs/baseline_audit/individual/FP02.jpg)

## FP03 · 186b1f42f355 · 13.000초

**같은 사람 단계 안의 세부·반복 동작** — 계란 투입과 그릇·손 움직임이 계속된다.

기준 라벨: Add eggs and scramble. 전체 OID: `186b1f42f355da727da479772dc2b20c334b614cd18f05720b57ffdaed9877b6`.

라벨: `Dataset/annotations/sha256-186b1f42f355/labels_장효준.csv` / 검수: `Dataset/annotations/sha256-186b1f42f355/labels_장효준.json`.

![FP03 원본 전후 프레임](C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109/experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/runs/baseline_audit/individual/FP03.jpg)

## FP04 · 186b1f42f355 · 15.000초

**같은 사람 단계 안의 세부·반복 동작** — 계란을 다시 깨서 넣는 같은 단계의 반복 동작이다.

기준 라벨: Add eggs and scramble. 전체 OID: `186b1f42f355da727da479772dc2b20c334b614cd18f05720b57ffdaed9877b6`.

라벨: `Dataset/annotations/sha256-186b1f42f355/labels_장효준.csv` / 검수: `Dataset/annotations/sha256-186b1f42f355/labels_장효준.json`.

![FP04 원본 전후 프레임](C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109/experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/runs/baseline_audit/individual/FP04.jpg)

## FP05 · 186b1f42f355 · 27.000초

**같은 사람 단계 안의 세부·반복 동작** — 22.5~51초 단계 안에서 계란·채소를 젓는다.

기준 라벨: Add vegetables and stir-fry with the eggs. 전체 OID: `186b1f42f355da727da479772dc2b20c334b614cd18f05720b57ffdaed9877b6`.

라벨: `Dataset/annotations/sha256-186b1f42f355/labels_장효준.csv` / 검수: `Dataset/annotations/sha256-186b1f42f355/labels_장효준.json`.

![FP05 원본 전후 프레임](C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109/experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/runs/baseline_audit/individual/FP05.jpg)

## FP06 · 186b1f42f355 · 42.000초

**같은 사람 단계 안의 세부·반복 동작** — 같은 단계에서 숟가락으로 젓고 뒤집는다.

기준 라벨: Add vegetables and stir-fry with the eggs. 전체 OID: `186b1f42f355da727da479772dc2b20c334b614cd18f05720b57ffdaed9877b6`.

라벨: `Dataset/annotations/sha256-186b1f42f355/labels_장효준.csv` / 검수: `Dataset/annotations/sha256-186b1f42f355/labels_장효준.json`.

![FP06 원본 전후 프레임](C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109/experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/runs/baseline_audit/individual/FP06.jpg)

## FP07 · 186b1f42f355 · 48.000초

**같은 사람 단계 안의 세부·반복 동작** — 같은 단계에서 젓고 뒤집는 동작이 이어진다.

기준 라벨: Add vegetables and stir-fry with the eggs. 전체 OID: `186b1f42f355da727da479772dc2b20c334b614cd18f05720b57ffdaed9877b6`.

라벨: `Dataset/annotations/sha256-186b1f42f355/labels_장효준.csv` / 검수: `Dataset/annotations/sha256-186b1f42f355/labels_장효준.json`.

![FP07 원본 전후 프레임](C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109/experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/runs/baseline_audit/individual/FP07.jpg)

## FP08 · 186b1f42f355 · 55.000초

**같은 사람 단계 안의 세부·반복 동작** — 55~56초 갈색 재료 그릇이 도착한다. 51초 시작 단계의 뒤쪽 세부 동작이다.

기준 라벨: Add the brown-diced meat and combine. 전체 OID: `186b1f42f355da727da479772dc2b20c334b614cd18f05720b57ffdaed9877b6`.

라벨: `Dataset/annotations/sha256-186b1f42f355/labels_장효준.csv` / 검수: `Dataset/annotations/sha256-186b1f42f355/labels_장효준.json`.

![FP08 원본 전후 프레임](C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109/experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/runs/baseline_audit/individual/FP08.jpg)

## FP09 · 186b1f42f355 · 68.000초

**같은 사람 단계 안의 세부·반복 동작** — 젓기 뒤 68.5~70초 흰 그릇이 보인다. 재료 정체는 불확실하며 같은 단계 안이다.

기준 라벨: Add the brown-diced meat and combine. 전체 OID: `186b1f42f355da727da479772dc2b20c334b614cd18f05720b57ffdaed9877b6`.

라벨: `Dataset/annotations/sha256-186b1f42f355/labels_장효준.csv` / 검수: `Dataset/annotations/sha256-186b1f42f355/labels_장효준.json`.

![FP09 원본 전후 프레임](C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109/experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/runs/baseline_audit/individual/FP09.jpg)

## FP10 · 186b1f42f355 · 95.000초

**같은 사람 단계 안의 세부·반복 동작** — 95~96초 흰 쌀 더미와 용기 취급이 보이며 83~142.5초 단계 안이다.

기준 라벨: Add rice and stir-fry. 전체 OID: `186b1f42f355da727da479772dc2b20c334b614cd18f05720b57ffdaed9877b6`.

라벨: `Dataset/annotations/sha256-186b1f42f355/labels_장효준.csv` / 검수: `Dataset/annotations/sha256-186b1f42f355/labels_장효준.json`.

![FP10 원본 전후 프레임](C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109/experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/runs/baseline_audit/individual/FP10.jpg)

## FP11 · 186b1f42f355 · 135.000초

**같은 사람 단계 안의 세부·반복 동작** — 135~136초 흰 알갱이·숟가락 투입이 보이나 정체는 불확실하다. 사람 단계 경계 142.5초보다 빠르다.

기준 라벨: Add rice and stir-fry. 전체 OID: `186b1f42f355da727da479772dc2b20c334b614cd18f05720b57ffdaed9877b6`.

라벨: `Dataset/annotations/sha256-186b1f42f355/labels_장효준.csv` / 검수: `Dataset/annotations/sha256-186b1f42f355/labels_장효준.json`.

![FP11 원본 전후 프레임](C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109/experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/runs/baseline_audit/individual/FP11.jpg)

## FP12 · 186b1f42f355 · 205.000초

**같은 사람 단계 안의 세부·반복 동작** — 205~206초 숟가락 투입·젓기이며 142.5~226초 단계 안이다.

기준 라벨: Season the rice and finish with greens. 전체 OID: `186b1f42f355da727da479772dc2b20c334b614cd18f05720b57ffdaed9877b6`.

라벨: `Dataset/annotations/sha256-186b1f42f355/labels_장효준.csv` / 검수: `Dataset/annotations/sha256-186b1f42f355/labels_장효준.json`.

![FP12 원본 전후 프레임](C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109/experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/runs/baseline_audit/individual/FP12.jpg)

## FP13 · 186b1f42f355 · 234.000초

**같은 사람 단계 안의 세부·반복 동작** — 234.5~236초 투명 용기로 담는 명확한 동작이다. 사람 서빙 시작은 226초다.

기준 라벨: Serve the fried rice in containers. 전체 OID: `186b1f42f355da727da479772dc2b20c334b614cd18f05720b57ffdaed9877b6`.

라벨: `Dataset/annotations/sha256-186b1f42f355/labels_장효준.csv` / 검수: `Dataset/annotations/sha256-186b1f42f355/labels_장효준.json`.

![FP13 원본 전후 프레임](C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109/experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/runs/baseline_audit/individual/FP13.jpg)

## FP14 · 186b1f42f355 · 245.000초

**같은 사람 단계 안의 세부·반복 동작** — 같은 서빙 단계에서 다음 떠담기가 이어진다.

기준 라벨: Serve the fried rice in containers. 전체 OID: `186b1f42f355da727da479772dc2b20c334b614cd18f05720b57ffdaed9877b6`.

라벨: `Dataset/annotations/sha256-186b1f42f355/labels_장효준.csv` / 검수: `Dataset/annotations/sha256-186b1f42f355/labels_장효준.json`.

![FP14 원본 전후 프레임](C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109/experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/runs/baseline_audit/individual/FP14.jpg)

## FP15 · 186b1f42f355 · 259.000초

**같은 사람 단계 안의 세부·반복 동작** — 같은 서빙 단계에서 다시 떠서 옮긴다.

기준 라벨: Serve the fried rice in containers. 전체 OID: `186b1f42f355da727da479772dc2b20c334b614cd18f05720b57ffdaed9877b6`.

라벨: `Dataset/annotations/sha256-186b1f42f355/labels_장효준.csv` / 검수: `Dataset/annotations/sha256-186b1f42f355/labels_장효준.json`.

![FP15 원본 전후 프레임](C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109/experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/runs/baseline_audit/individual/FP15.jpg)

## FP16 · 186b1f42f355 · 303.000초

**같은 사람 단계 안의 세부·반복 동작** — 남은 밥을 용기에 반복해서 담는다.

기준 라벨: Serve the fried rice in containers. 전체 OID: `186b1f42f355da727da479772dc2b20c334b614cd18f05720b57ffdaed9877b6`.

라벨: `Dataset/annotations/sha256-186b1f42f355/labels_장효준.csv` / 검수: `Dataset/annotations/sha256-186b1f42f355/labels_장효준.json`.

![FP16 원본 전후 프레임](C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109/experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/runs/baseline_audit/individual/FP16.jpg)

## FP17 · 186b1f42f355 · 317.000초

**같은 사람 단계 안의 세부·반복 동작** — 팬의 남은 밥을 긁어 모으며 서빙 단계 안이다.

기준 라벨: Serve the fried rice in containers. 전체 OID: `186b1f42f355da727da479772dc2b20c334b614cd18f05720b57ffdaed9877b6`.

라벨: `Dataset/annotations/sha256-186b1f42f355/labels_장효준.csv` / 검수: `Dataset/annotations/sha256-186b1f42f355/labels_장효준.json`.

![FP17 원본 전후 프레임](C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109/experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/runs/baseline_audit/individual/FP17.jpg)

## FP18 · 186b1f42f355 · 320.000초

**같은 사람 단계 안의 세부·반복 동작** — 그릇·국자로 남은 밥을 긁어 담는다.

기준 라벨: Serve the fried rice in containers. 전체 OID: `186b1f42f355da727da479772dc2b20c334b614cd18f05720b57ffdaed9877b6`.

라벨: `Dataset/annotations/sha256-186b1f42f355/labels_장효준.csv` / 검수: `Dataset/annotations/sha256-186b1f42f355/labels_장효준.json`.

![FP18 원본 전후 프레임](C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109/experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/runs/baseline_audit/individual/FP18.jpg)

## FP19 · 714664eea0a8 · 6.000초

**사람 단계 시작과 시각 단서의 시점 차이** — 4~6초 후추 알갱이 투입이 이어진다. 참조 2.288초보다 늦어 FN03과 연결된다.

기준 라벨: Add peppercorns. 전체 OID: `714664eea0a8de3b8686b6e2877418079753c187d104798cda96c901fe1409a7`.

라벨: `Dataset/annotations/sha256-714664eea0a8/labels_고지혁.csv` / 검수: `Dataset/annotations/sha256-714664eea0a8/labels_고지혁.json`.

![FP19 원본 전후 프레임](C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109/experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/runs/baseline_audit/individual/FP19.jpg)

## FP20 · 714664eea0a8 · 13.000초

**사람 단계 시작과 시각 단서의 시점 차이** — 13초부터 도구가 들어와 고기를 움직인다. 참조 조리 시작 8.566초보다 늦다.

기준 라벨: Stir-fry the chicken. 전체 OID: `714664eea0a8de3b8686b6e2877418079753c187d104798cda96c901fe1409a7`.

라벨: `Dataset/annotations/sha256-714664eea0a8/labels_고지혁.csv` / 검수: `Dataset/annotations/sha256-714664eea0a8/labels_고지혁.json`.

![FP20 원본 전후 프레임](C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109/experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/runs/baseline_audit/individual/FP20.jpg)

## FP21 · 714664eea0a8 · 43.000초

**같은 사람 단계 안의 세부·반복 동작** — 8.566~108.3초의 긴 단계 안에서 고기를 젓고 뒤집는다.

기준 라벨: Stir-fry the chicken. 전체 OID: `714664eea0a8de3b8686b6e2877418079753c187d104798cda96c901fe1409a7`.

라벨: `Dataset/annotations/sha256-714664eea0a8/labels_고지혁.csv` / 검수: `Dataset/annotations/sha256-714664eea0a8/labels_고지혁.json`.

![FP21 원본 전후 프레임](C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109/experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/runs/baseline_audit/individual/FP21.jpg)

## FP22 · 714664eea0a8 · 54.000초

**같은 사람 단계 안의 세부·반복 동작** — 같은 고기 조리 단계의 반복 젓기다.

기준 라벨: Stir-fry the chicken. 전체 OID: `714664eea0a8de3b8686b6e2877418079753c187d104798cda96c901fe1409a7`.

라벨: `Dataset/annotations/sha256-714664eea0a8/labels_고지혁.csv` / 검수: `Dataset/annotations/sha256-714664eea0a8/labels_고지혁.json`.

![FP22 원본 전후 프레임](C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109/experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/runs/baseline_audit/individual/FP22.jpg)

## FP23 · 714664eea0a8 · 103.000초

**같은 사람 단계 안의 세부·반복 동작** — 채소 투입 108.3초 이전 고기 젓기다.

기준 라벨: Stir-fry the chicken. 전체 OID: `714664eea0a8de3b8686b6e2877418079753c187d104798cda96c901fe1409a7`.

라벨: `Dataset/annotations/sha256-714664eea0a8/labels_고지혁.csv` / 검수: `Dataset/annotations/sha256-714664eea0a8/labels_고지혁.json`.

![FP23 원본 전후 프레임](C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109/experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/runs/baseline_audit/individual/FP23.jpg)

## FP24 · 714664eea0a8 · 111.000초

**같은 사람 단계 안의 세부·반복 동작** — 109~113초 계속되는 채소 투입이다. 109초 예측 외의 추가 경계다.

기준 라벨: Add scallions. 전체 OID: `714664eea0a8de3b8686b6e2877418079753c187d104798cda96c901fe1409a7`.

라벨: `Dataset/annotations/sha256-714664eea0a8/labels_고지혁.csv` / 검수: `Dataset/annotations/sha256-714664eea0a8/labels_고지혁.json`.

![FP24 원본 전후 프레임](C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109/experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/runs/baseline_audit/individual/FP24.jpg)

## FP25 · cd3537d8be76 · 1.000초

**첫 단계 안의 추가 검출** — 처음 시작한 기름·준비 단계 안에서 손·숟가락이 움직인다.

기준 라벨: Oil and prepare the wok. 전체 OID: `cd3537d8be76279472851d3ccd801defc459508c57b61d58037713f23a42155d`.

라벨: `Dataset/annotations/sha256-cd3537d8be76/labels_박재현.csv` / 검수: `Dataset/annotations/sha256-cd3537d8be76/labels_박재현.json`.

![FP25 원본 전후 프레임](C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109/experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/runs/baseline_audit/individual/FP25.jpg)

## FP26 · cd3537d8be76 · 14.000초

**같은 사람 단계 안의 세부·반복 동작** — 14~15초 계란 투입이며 사람 단계 시작 5.5초 이후의 세부 동작이다.

기준 라벨: Add eggs and scramble. 전체 OID: `cd3537d8be76279472851d3ccd801defc459508c57b61d58037713f23a42155d`.

라벨: `Dataset/annotations/sha256-cd3537d8be76/labels_박재현.csv` / 검수: `Dataset/annotations/sha256-cd3537d8be76/labels_박재현.json`.

![FP26 원본 전후 프레임](C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109/experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/runs/baseline_audit/individual/FP26.jpg)

## FP27 · cd3537d8be76 · 22.000초

**시각 변화가 작은 전환 또는 장면** — 20~24초 계란이 놓여 있고 표면 조리 변화가 보인다. 명확한 새 동작은 보이지 않는다.

기준 라벨: Add eggs and scramble. 전체 OID: `cd3537d8be76279472851d3ccd801defc459508c57b61d58037713f23a42155d`.

라벨: `Dataset/annotations/sha256-cd3537d8be76/labels_박재현.csv` / 검수: `Dataset/annotations/sha256-cd3537d8be76/labels_박재현.json`.

![FP27 원본 전후 프레임](C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109/experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/runs/baseline_audit/individual/FP27.jpg)

## FP28 · cd3537d8be76 · 42.000초

**같은 사람 단계 안의 세부·반복 동작** — 25~52.5초 단계 안에서 계란·채소를 젓고 뒤집는다.

기준 라벨: Add vegetables and stir-fry with the eggs. 전체 OID: `cd3537d8be76279472851d3ccd801defc459508c57b61d58037713f23a42155d`.

라벨: `Dataset/annotations/sha256-cd3537d8be76/labels_박재현.csv` / 검수: `Dataset/annotations/sha256-cd3537d8be76/labels_박재현.json`.

![FP28 원본 전후 프레임](C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109/experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/runs/baseline_audit/individual/FP28.jpg)

## FP29 · cd3537d8be76 · 45.000초

**같은 사람 단계 안의 세부·반복 동작** — 같은 단계에서 뒤집기가 계속된다.

기준 라벨: Add vegetables and stir-fry with the eggs. 전체 OID: `cd3537d8be76279472851d3ccd801defc459508c57b61d58037713f23a42155d`.

라벨: `Dataset/annotations/sha256-cd3537d8be76/labels_박재현.csv` / 검수: `Dataset/annotations/sha256-cd3537d8be76/labels_박재현.json`.

![FP29 원본 전후 프레임](C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109/experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/runs/baseline_audit/individual/FP29.jpg)

## FP30 · cd3537d8be76 · 50.000초

**같은 사람 단계 안의 세부·반복 동작** — 50초 잠시 놓인 뒤 51.5초 도구가 움직인다. 새 재료 투입은 보이지 않는다.

기준 라벨: Add vegetables and stir-fry with the eggs. 전체 OID: `cd3537d8be76279472851d3ccd801defc459508c57b61d58037713f23a42155d`.

라벨: `Dataset/annotations/sha256-cd3537d8be76/labels_박재현.csv` / 검수: `Dataset/annotations/sha256-cd3537d8be76/labels_박재현.json`.

![FP30 원본 전후 프레임](C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109/experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/runs/baseline_audit/individual/FP30.jpg)

## FP31 · cd3537d8be76 · 58.000초

**사람 단계 시작과 시각 단서의 시점 차이** — 58.5~60초 갈색 음식이 들어간다. 참조 52.5초보다 명확한 단서가 늦다.

기준 라벨: Add the diced ingredients and meat. 전체 OID: `cd3537d8be76279472851d3ccd801defc459508c57b61d58037713f23a42155d`.

라벨: `Dataset/annotations/sha256-cd3537d8be76/labels_박재현.csv` / 검수: `Dataset/annotations/sha256-cd3537d8be76/labels_박재현.json`.

![FP31 원본 전후 프레임](C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109/experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/runs/baseline_audit/individual/FP31.jpg)

## FP32 · cd3537d8be76 · 91.000초

**같은 사람 단계 안의 세부·반복 동작** — 91초 쌀·도구 취급이며 88초 시작한 쌀 투입 단계 안이다.

기준 라벨: Add rice and stir-fry. 전체 OID: `cd3537d8be76279472851d3ccd801defc459508c57b61d58037713f23a42155d`.

라벨: `Dataset/annotations/sha256-cd3537d8be76/labels_박재현.csv` / 검수: `Dataset/annotations/sha256-cd3537d8be76/labels_박재현.json`.

![FP32 원본 전후 프레임](C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109/experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/runs/baseline_audit/individual/FP32.jpg)

## FP33 · cd3537d8be76 · 98.000초

**같은 사람 단계 안의 세부·반복 동작** — 98초 이후 쌀 그릇을 다시 취급하는 같은 단계의 동작이다.

기준 라벨: Add rice and stir-fry. 전체 OID: `cd3537d8be76279472851d3ccd801defc459508c57b61d58037713f23a42155d`.

라벨: `Dataset/annotations/sha256-cd3537d8be76/labels_박재현.csv` / 검수: `Dataset/annotations/sha256-cd3537d8be76/labels_박재현.json`.

![FP33 원본 전후 프레임](C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109/experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/runs/baseline_audit/individual/FP33.jpg)

## FP34 · cd3537d8be76 · 207.000초

**같은 사람 단계 안의 세부·반복 동작** — 206~207.5초 투명 용기에 담으며 사람 서빙 시작 199.5초 이후다.

기준 라벨: Serve the fried rice. 전체 OID: `cd3537d8be76279472851d3ccd801defc459508c57b61d58037713f23a42155d`.

라벨: `Dataset/annotations/sha256-cd3537d8be76/labels_박재현.csv` / 검수: `Dataset/annotations/sha256-cd3537d8be76/labels_박재현.json`.

![FP34 원본 전후 프레임](C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109/experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/runs/baseline_audit/individual/FP34.jpg)

## FP35 · cd3537d8be76 · 212.000초

**같은 사람 단계 안의 세부·반복 동작** — 다음 용기와 떠담기 동작이 같은 서빙 단계에서 이어진다.

기준 라벨: Serve the fried rice. 전체 OID: `cd3537d8be76279472851d3ccd801defc459508c57b61d58037713f23a42155d`.

라벨: `Dataset/annotations/sha256-cd3537d8be76/labels_박재현.csv` / 검수: `Dataset/annotations/sha256-cd3537d8be76/labels_박재현.json`.

![FP35 원본 전후 프레임](C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109/experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/runs/baseline_audit/individual/FP35.jpg)

## FP36 · cd3537d8be76 · 237.000초

**같은 사람 단계 안의 세부·반복 동작** — 199.5~243초 서빙 단계에서 남은 밥을 긁는다.

기준 라벨: Serve the fried rice. 전체 OID: `cd3537d8be76279472851d3ccd801defc459508c57b61d58037713f23a42155d`.

라벨: `Dataset/annotations/sha256-cd3537d8be76/labels_박재현.csv` / 검수: `Dataset/annotations/sha256-cd3537d8be76/labels_박재현.json`.

![FP36 원본 전후 프레임](C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109/experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/runs/baseline_audit/individual/FP36.jpg)

## FP37 · cd3537d8be76 · 260.000초

**같은 사람 단계 안의 세부·반복 동작** — 258~262초 이미 빈 팬을 긁는 같은 정리 단계의 반복이다.

기준 라벨: Clear the wok after serving. 전체 OID: `cd3537d8be76279472851d3ccd801defc459508c57b61d58037713f23a42155d`.

라벨: `Dataset/annotations/sha256-cd3537d8be76/labels_박재현.csv` / 검수: `Dataset/annotations/sha256-cd3537d8be76/labels_박재현.json`.

![FP37 원본 전후 프레임](C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109/experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/runs/baseline_audit/individual/FP37.jpg)

## FP38 · e278c5b57242 · 56.000초

**같은 사람 단계 안의 세부·반복 동작** — 49~116초 조리 단계 안에서 55~57초 양파를 젓는다.

기준 라벨: Cooking beef and vegetables. 전체 OID: `e278c5b572428bc325fed2231cf7f8faa7dedf3d450113aa5808789ee6f02cc2`.

라벨: `Dataset/annotations/sha256-e278c5b57242/labels_진미리.csv` / 검수: `Dataset/annotations/sha256-e278c5b57242/labels_진미리.json`.

![FP38 원본 전후 프레임](C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109/experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/runs/baseline_audit/individual/FP38.jpg)

## FP39 · e278c5b57242 · 71.000초

**같은 사람 단계 안의 세부·반복 동작** — 70~73초 같은 양파 조리 단계의 반복 젓기다.

기준 라벨: Cooking beef and vegetables. 전체 OID: `e278c5b572428bc325fed2231cf7f8faa7dedf3d450113aa5808789ee6f02cc2`.

라벨: `Dataset/annotations/sha256-e278c5b57242/labels_진미리.csv` / 검수: `Dataset/annotations/sha256-e278c5b57242/labels_진미리.json`.

![FP39 원본 전후 프레임](C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109/experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/runs/baseline_audit/individual/FP39.jpg)

## FP40 · e278c5b57242 · 80.000초

**같은 사람 단계 안의 세부·반복 동작** — 80초 이후 같은 양파 조리 단계에서 젓는다.

기준 라벨: Cooking beef and vegetables. 전체 OID: `e278c5b572428bc325fed2231cf7f8faa7dedf3d450113aa5808789ee6f02cc2`.

라벨: `Dataset/annotations/sha256-e278c5b57242/labels_진미리.csv` / 검수: `Dataset/annotations/sha256-e278c5b57242/labels_진미리.json`.

![FP40 원본 전후 프레임](C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109/experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/runs/baseline_audit/individual/FP40.jpg)

## FP41 · e278c5b57242 · 97.000초

**시각 변화가 작은 전환 또는 장면** — 95.5~97.5초 양파가 대체로 놓여 있다. 손·도구는 98.5초에 접근한다.

기준 라벨: Cooking beef and vegetables. 전체 OID: `e278c5b572428bc325fed2231cf7f8faa7dedf3d450113aa5808789ee6f02cc2`.

라벨: `Dataset/annotations/sha256-e278c5b57242/labels_진미리.csv` / 검수: `Dataset/annotations/sha256-e278c5b57242/labels_진미리.json`.

![FP41 원본 전후 프레임](C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109/experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/runs/baseline_audit/individual/FP41.jpg)

## FP42 · e278c5b57242 · 110.000초

**같은 사람 단계 안의 세부·반복 동작** — 109.5~112초 같은 양파 조리 단계에서 젓는다.

기준 라벨: Cooking beef and vegetables. 전체 OID: `e278c5b572428bc325fed2231cf7f8faa7dedf3d450113aa5808789ee6f02cc2`.

라벨: `Dataset/annotations/sha256-e278c5b57242/labels_진미리.csv` / 검수: `Dataset/annotations/sha256-e278c5b57242/labels_진미리.json`.

![FP42 원본 전후 프레임](C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109/experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/runs/baseline_audit/individual/FP42.jpg)

## FP43 · e278c5b57242 · 210.000초

**같은 사람 단계 안의 세부·반복 동작** — 173~246초 조리 단계 안에서 208~210초 내용물·숟가락이 움직인다.

기준 라벨: Cooking beef and vegetables. 전체 OID: `e278c5b572428bc325fed2231cf7f8faa7dedf3d450113aa5808789ee6f02cc2`.

라벨: `Dataset/annotations/sha256-e278c5b57242/labels_진미리.csv` / 검수: `Dataset/annotations/sha256-e278c5b57242/labels_진미리.json`.

![FP43 원본 전후 프레임](C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109/experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/runs/baseline_audit/individual/FP43.jpg)

## FP44 · e278c5b57242 · 213.000초

**같은 사람 단계 안의 세부·반복 동작** — 211~212.5초 잠시 놓인 뒤 213초부터 다시 젓는다.

기준 라벨: Cooking beef and vegetables. 전체 OID: `e278c5b572428bc325fed2231cf7f8faa7dedf3d450113aa5808789ee6f02cc2`.

라벨: `Dataset/annotations/sha256-e278c5b57242/labels_진미리.csv` / 검수: `Dataset/annotations/sha256-e278c5b57242/labels_진미리.json`.

![FP44 원본 전후 프레임](C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109/experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/runs/baseline_audit/individual/FP44.jpg)

## FP45 · e278c5b57242 · 223.000초

**같은 사람 단계 안의 세부·반복 동작** — 221~225초 숟가락 움직임이 이어지는 같은 단계다.

기준 라벨: Cooking beef and vegetables. 전체 OID: `e278c5b572428bc325fed2231cf7f8faa7dedf3d450113aa5808789ee6f02cc2`.

라벨: `Dataset/annotations/sha256-e278c5b57242/labels_진미리.csv` / 검수: `Dataset/annotations/sha256-e278c5b57242/labels_진미리.json`.

![FP45 원본 전후 프레임](C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109/experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/runs/baseline_audit/individual/FP45.jpg)

## FP46 · f52dc07b0853 · 1.000초

**첫 단계 안의 추가 검출** — 0.5~1.5초 화구 조절부를 만지고 3초에 불꽃이 보인다. 첫 단계 안이다.

기준 라벨: Heat the pan and add oil. 전체 OID: `f52dc07b0853d383de0049a517c67969cd94c544b0b1881ac648927e18816fa1`.

라벨: `Dataset/annotations/sha256-f52dc07b0853/labels_장효준.csv` / 검수: `Dataset/annotations/sha256-f52dc07b0853/labels_장효준.json`.

![FP46 원본 전후 프레임](C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109/experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/runs/baseline_audit/individual/FP46.jpg)

## FP47 · f52dc07b0853 · 4.000초

**첫 단계 안의 추가 검출** — 불꽃이 있는 팬 옆에서 손이 물러나는 첫 단계의 동작이다.

기준 라벨: Heat the pan and add oil. 전체 OID: `f52dc07b0853d383de0049a517c67969cd94c544b0b1881ac648927e18816fa1`.

라벨: `Dataset/annotations/sha256-f52dc07b0853/labels_장효준.csv` / 검수: `Dataset/annotations/sha256-f52dc07b0853/labels_장효준.json`.

![FP47 원본 전후 프레임](C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109/experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/runs/baseline_audit/individual/FP47.jpg)

## FP48 · f52dc07b0853 · 11.000초

**시각 변화가 작은 전환 또는 장면** — 9~13초 기름 무늬가 퍼진다. 새 손·도구 동작은 보이지 않는다.

기준 라벨: Heat the pan and add oil. 전체 OID: `f52dc07b0853d383de0049a517c67969cd94c544b0b1881ac648927e18816fa1`.

라벨: `Dataset/annotations/sha256-f52dc07b0853/labels_장효준.csv` / 검수: `Dataset/annotations/sha256-f52dc07b0853/labels_장효준.json`.

![FP48 원본 전후 프레임](C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109/experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/runs/baseline_audit/individual/FP48.jpg)

## FP49 · f52dc07b0853 · 13.000초

**시각 변화가 작은 전환 또는 장면** — 11~15초 기름이 놓여 있으며 명확한 새 동작은 보이지 않는다.

기준 라벨: Heat the pan and add oil. 전체 OID: `f52dc07b0853d383de0049a517c67969cd94c544b0b1881ac648927e18816fa1`.

라벨: `Dataset/annotations/sha256-f52dc07b0853/labels_장효준.csv` / 검수: `Dataset/annotations/sha256-f52dc07b0853/labels_장효준.json`.

![FP49 원본 전후 프레임](C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109/experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/runs/baseline_audit/individual/FP49.jpg)

## FP50 · f52dc07b0853 · 19.000초

**시각 변화가 작은 전환 또는 장면** — 17~21초 기름이 놓여 있으며 명확한 새 동작은 보이지 않는다.

기준 라벨: Heat the pan and add oil. 전체 OID: `f52dc07b0853d383de0049a517c67969cd94c544b0b1881ac648927e18816fa1`.

라벨: `Dataset/annotations/sha256-f52dc07b0853/labels_장효준.csv` / 검수: `Dataset/annotations/sha256-f52dc07b0853/labels_장효준.json`.

![FP50 원본 전후 프레임](C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109/experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/runs/baseline_audit/individual/FP50.jpg)

## FP51 · f52dc07b0853 · 44.000초

**같은 사람 단계 안의 세부·반복 동작** — 43초 양파를 젓고 45초 손이 물러난다. 35~125초 단계 안이다.

기준 라벨: Add diced onion and saute until softened. 전체 OID: `f52dc07b0853d383de0049a517c67969cd94c544b0b1881ac648927e18816fa1`.

라벨: `Dataset/annotations/sha256-f52dc07b0853/labels_장효준.csv` / 검수: `Dataset/annotations/sha256-f52dc07b0853/labels_장효준.json`.

![FP51 원본 전후 프레임](C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109/experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/runs/baseline_audit/individual/FP51.jpg)

## FP52 · f52dc07b0853 · 85.000초

**같은 사람 단계 안의 세부·반복 동작** — 85.5~86초 같은 양파 조리 단계에서 젓는다.

기준 라벨: Add diced onion and saute until softened. 전체 OID: `f52dc07b0853d383de0049a517c67969cd94c544b0b1881ac648927e18816fa1`.

라벨: `Dataset/annotations/sha256-f52dc07b0853/labels_장효준.csv` / 검수: `Dataset/annotations/sha256-f52dc07b0853/labels_장효준.json`.

![FP52 원본 전후 프레임](C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109/experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/runs/baseline_audit/individual/FP52.jpg)

## FP53 · f52dc07b0853 · 104.000초

**같은 사람 단계 안의 세부·반복 동작** — 104초 이후 같은 양파 조리 단계에서 젓는다.

기준 라벨: Add diced onion and saute until softened. 전체 OID: `f52dc07b0853d383de0049a517c67969cd94c544b0b1881ac648927e18816fa1`.

라벨: `Dataset/annotations/sha256-f52dc07b0853/labels_장효준.csv` / 검수: `Dataset/annotations/sha256-f52dc07b0853/labels_장효준.json`.

![FP53 원본 전후 프레임](C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109/experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/runs/baseline_audit/individual/FP53.jpg)

## FP54 · f52dc07b0853 · 116.000초

**같은 사람 단계 안의 세부·반복 동작** — 116초 이후 같은 양파 조리 단계에서 젓는다.

기준 라벨: Add diced onion and saute until softened. 전체 OID: `f52dc07b0853d383de0049a517c67969cd94c544b0b1881ac648927e18816fa1`.

라벨: `Dataset/annotations/sha256-f52dc07b0853/labels_장효준.csv` / 검수: `Dataset/annotations/sha256-f52dc07b0853/labels_장효준.json`.

![FP54 원본 전후 프레임](C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109/experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/runs/baseline_audit/individual/FP54.jpg)

## FP55 · f52dc07b0853 · 130.000초

**같은 사람 단계 안의 세부·반복 동작** — 128~130초 붉은 재료가 들어간다. 125초 시작 단계가 이미 투입·젓기를 포함한다.

기준 라벨: Add meat, mushrooms, and other ingredients, then stir-fry. 전체 OID: `f52dc07b0853d383de0049a517c67969cd94c544b0b1881ac648927e18816fa1`.

라벨: `Dataset/annotations/sha256-f52dc07b0853/labels_장효준.csv` / 검수: `Dataset/annotations/sha256-f52dc07b0853/labels_장효준.json`.

![FP55 원본 전후 프레임](C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109/experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/runs/baseline_audit/individual/FP55.jpg)

## FP56 · f52dc07b0853 · 154.000초

**같은 사람 단계 안의 세부·반복 동작** — 152~154초 고기·양파를 젓고 155초 잠시 놓는다. 같은 단계다.

기준 라벨: Add meat, mushrooms, and other ingredients, then stir-fry. 전체 OID: `f52dc07b0853d383de0049a517c67969cd94c544b0b1881ac648927e18816fa1`.

라벨: `Dataset/annotations/sha256-f52dc07b0853/labels_장효준.csv` / 검수: `Dataset/annotations/sha256-f52dc07b0853/labels_장효준.json`.

![FP56 원본 전후 프레임](C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109/experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/runs/baseline_audit/individual/FP56.jpg)

## FP57 · f52dc07b0853 · 179.000초

**시각 변화가 작은 전환 또는 장면** — 177~178초 도구 움직임 뒤 179~181초 조용하다. 새 단계 단서는 작다.

기준 라벨: Add meat, mushrooms, and other ingredients, then stir-fry. 전체 OID: `f52dc07b0853d383de0049a517c67969cd94c544b0b1881ac648927e18816fa1`.

라벨: `Dataset/annotations/sha256-f52dc07b0853/labels_장효준.csv` / 검수: `Dataset/annotations/sha256-f52dc07b0853/labels_장효준.json`.

![FP57 원본 전후 프레임](C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109/experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/runs/baseline_audit/individual/FP57.jpg)

## FP58 · f52dc07b0853 · 182.000초

**사람 단계 시작과 시각 단서의 시점 차이** — 181.5~182초 쌀 용기가 도착하고 182.5~184초 쌀 더미가 생긴다. 참조 185초보다 빠르다.

기준 라벨: Add meat, mushrooms, and other ingredients, then stir-fry. 전체 OID: `f52dc07b0853d383de0049a517c67969cd94c544b0b1881ac648927e18816fa1`.

라벨: `Dataset/annotations/sha256-f52dc07b0853/labels_장효준.csv` / 검수: `Dataset/annotations/sha256-f52dc07b0853/labels_장효준.json`.

![FP58 원본 전후 프레임](C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109/experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/runs/baseline_audit/individual/FP58.jpg)

## FP59 · f52dc07b0853 · 193.000초

**같은 사람 단계 안의 세부·반복 동작** — 191초 쌀 위 소스가 이미 있고 193.5~195초 도구가 움직인다. 185~281초 단계 안이다.

기준 라벨: Add rice and sauce, then stir-fry until combined. 전체 OID: `f52dc07b0853d383de0049a517c67969cd94c544b0b1881ac648927e18816fa1`.

라벨: `Dataset/annotations/sha256-f52dc07b0853/labels_장효준.csv` / 검수: `Dataset/annotations/sha256-f52dc07b0853/labels_장효준.json`.

![FP59 원본 전후 프레임](C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109/experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/runs/baseline_audit/individual/FP59.jpg)

## FP60 · f8e7f7b814e3 · 30.000초

**같은 사람 단계 안의 세부·반복 동작** — 30~31초 채소·용기를 취급하고 뒤집는다. 14~41.5초 단계 안이다.

기준 라벨: Add vegetables and stir-fry with the eggs. 전체 OID: `f8e7f7b814e3d617e4c372817837935d4dabfc4bce39ca6e15fc71ce2994b772`.

라벨: `Dataset/annotations/sha256-f8e7f7b814e3/labels_박재현.csv` / 검수: `Dataset/annotations/sha256-f8e7f7b814e3/labels_박재현.json`.

![FP60 원본 전후 프레임](C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109/experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/runs/baseline_audit/individual/FP60.jpg)

## FP61 · f8e7f7b814e3 · 39.000초

**같은 사람 단계 안의 세부·반복 동작** — 39~41초 같은 단계에서 도구로 젓는다.

기준 라벨: Add vegetables and stir-fry with the eggs. 전체 OID: `f8e7f7b814e3d617e4c372817837935d4dabfc4bce39ca6e15fc71ce2994b772`.

라벨: `Dataset/annotations/sha256-f8e7f7b814e3/labels_박재현.csv` / 검수: `Dataset/annotations/sha256-f8e7f7b814e3/labels_박재현.json`.

![FP61 원본 전후 프레임](C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109/experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/runs/baseline_audit/individual/FP61.jpg)

## FP62 · f8e7f7b814e3 · 44.000초

**사람 단계 시작과 시각 단서의 시점 차이** — 44~45.5초 갈색 음식이 든 그릇과 투입이 보인다. 참조 41.5초보다 늦다.

기준 라벨: Add the diced meat and combine the mixture. 전체 OID: `f8e7f7b814e3d617e4c372817837935d4dabfc4bce39ca6e15fc71ce2994b772`.

라벨: `Dataset/annotations/sha256-f8e7f7b814e3/labels_박재현.csv` / 검수: `Dataset/annotations/sha256-f8e7f7b814e3/labels_박재현.json`.

![FP62 원본 전후 프레임](C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109/experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/runs/baseline_audit/individual/FP62.jpg)

## FP63 · f8e7f7b814e3 · 52.000초

**같은 사람 단계 안의 세부·반복 동작** — 41.5~69.5초 단계에서 52초 도구로 젓고 뒤집는다.

기준 라벨: Add the diced meat and combine the mixture. 전체 OID: `f8e7f7b814e3d617e4c372817837935d4dabfc4bce39ca6e15fc71ce2994b772`.

라벨: `Dataset/annotations/sha256-f8e7f7b814e3/labels_박재현.csv` / 검수: `Dataset/annotations/sha256-f8e7f7b814e3/labels_박재현.json`.

![FP63 원본 전후 프레임](C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109/experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/runs/baseline_audit/individual/FP63.jpg)

## FP64 · f8e7f7b814e3 · 74.000초

**사람 단계 시작과 시각 단서의 시점 차이** — 74초 이미 들어간 쌀을 도구로 젓는다. 참조 쌀 투입 69.5초보다 늦다.

기준 라벨: Add rice and stir-fry. 전체 OID: `f8e7f7b814e3d617e4c372817837935d4dabfc4bce39ca6e15fc71ce2994b772`.

라벨: `Dataset/annotations/sha256-f8e7f7b814e3/labels_박재현.csv` / 검수: `Dataset/annotations/sha256-f8e7f7b814e3/labels_박재현.json`.

![FP64 원본 전후 프레임](C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109/experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/runs/baseline_audit/individual/FP64.jpg)

## FP65 · f8e7f7b814e3 · 171.000초

**같은 사람 단계 안의 세부·반복 동작** — 170~172초 흰 그릇에 떠담으며 168.5~244.5초 서빙 단계 안이다.

기준 라벨: Serve the fried rice. 전체 OID: `f8e7f7b814e3d617e4c372817837935d4dabfc4bce39ca6e15fc71ce2994b772`.

라벨: `Dataset/annotations/sha256-f8e7f7b814e3/labels_박재현.csv` / 검수: `Dataset/annotations/sha256-f8e7f7b814e3/labels_박재현.json`.

![FP65 원본 전후 프레임](C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109/experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/runs/baseline_audit/individual/FP65.jpg)

## FP66 · f8e7f7b814e3 · 178.000초

**같은 사람 단계 안의 세부·반복 동작** — 같은 단계에서 그릇으로 반복해서 담는다.

기준 라벨: Serve the fried rice. 전체 OID: `f8e7f7b814e3d617e4c372817837935d4dabfc4bce39ca6e15fc71ce2994b772`.

라벨: `Dataset/annotations/sha256-f8e7f7b814e3/labels_박재현.csv` / 검수: `Dataset/annotations/sha256-f8e7f7b814e3/labels_박재현.json`.

![FP66 원본 전후 프레임](C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109/experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/runs/baseline_audit/individual/FP66.jpg)

## FP67 · f8e7f7b814e3 · 203.000초

**같은 사람 단계 안의 세부·반복 동작** — 202.5~205초 투명 용기에 담는 같은 서빙 단계다.

기준 라벨: Serve the fried rice. 전체 OID: `f8e7f7b814e3d617e4c372817837935d4dabfc4bce39ca6e15fc71ce2994b772`.

라벨: `Dataset/annotations/sha256-f8e7f7b814e3/labels_박재현.csv` / 검수: `Dataset/annotations/sha256-f8e7f7b814e3/labels_박재현.json`.

![FP67 원본 전후 프레임](C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109/experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/runs/baseline_audit/individual/FP67.jpg)

## FP68 · f8e7f7b814e3 · 227.000초

**같은 사람 단계 안의 세부·반복 동작** — 남은 밥을 다시 떠담는 같은 단계다.

기준 라벨: Serve the fried rice. 전체 OID: `f8e7f7b814e3d617e4c372817837935d4dabfc4bce39ca6e15fc71ce2994b772`.

라벨: `Dataset/annotations/sha256-f8e7f7b814e3/labels_박재현.csv` / 검수: `Dataset/annotations/sha256-f8e7f7b814e3/labels_박재현.json`.

![FP68 원본 전후 프레임](C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109/experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/runs/baseline_audit/individual/FP68.jpg)

## FP69 · f8e7f7b814e3 · 236.000초

**같은 사람 단계 안의 세부·반복 동작** — 236.5초 이후 작은 금속 그릇과 함께 남은 것을 긁는다.

기준 라벨: Serve the fried rice. 전체 OID: `f8e7f7b814e3d617e4c372817837935d4dabfc4bce39ca6e15fc71ce2994b772`.

라벨: `Dataset/annotations/sha256-f8e7f7b814e3/labels_박재현.csv` / 검수: `Dataset/annotations/sha256-f8e7f7b814e3/labels_박재현.json`.

![FP69 원본 전후 프레임](C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109/experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/runs/baseline_audit/individual/FP69.jpg)

## FP70 · f8e7f7b814e3 · 241.000초

**같은 사람 단계 안의 세부·반복 동작** — 서빙 단계 안에서 팬을 긁고 그릇의 음식을 취급한다.

기준 라벨: Serve the fried rice. 전체 OID: `f8e7f7b814e3d617e4c372817837935d4dabfc4bce39ca6e15fc71ce2994b772`.

라벨: `Dataset/annotations/sha256-f8e7f7b814e3/labels_박재현.csv` / 검수: `Dataset/annotations/sha256-f8e7f7b814e3/labels_박재현.json`.

![FP70 원본 전후 프레임](C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109/experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/runs/baseline_audit/individual/FP70.jpg)

## FP71 · f8e7f7b814e3 · 246.000초

**사람 단계 시작과 시각 단서의 시점 차이** — 244~248초 빈 팬 긁기이며 참조 244.5초보다 선택점 246초가 1.5초 늦다.

기준 라벨: Clear the wok. 전체 OID: `f8e7f7b814e3d617e4c372817837935d4dabfc4bce39ca6e15fc71ce2994b772`.

라벨: `Dataset/annotations/sha256-f8e7f7b814e3/labels_박재현.csv` / 검수: `Dataset/annotations/sha256-f8e7f7b814e3/labels_박재현.json`.

![FP71 원본 전후 프레임](C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109/experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/runs/baseline_audit/individual/FP71.jpg)

## FP72 · f8e7f7b814e3 · 251.000초

**같은 사람 단계 안의 세부·반복 동작** — 249~253초 같은 빈 팬 긁기가 이어지고 251.5초 이후 손·그릇이 보인다.

기준 라벨: Clear the wok. 전체 OID: `f8e7f7b814e3d617e4c372817837935d4dabfc4bce39ca6e15fc71ce2994b772`.

라벨: `Dataset/annotations/sha256-f8e7f7b814e3/labels_박재현.csv` / 검수: `Dataset/annotations/sha256-f8e7f7b814e3/labels_박재현.json`.

![FP72 원본 전후 프레임](C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109/experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/runs/baseline_audit/individual/FP72.jpg)
