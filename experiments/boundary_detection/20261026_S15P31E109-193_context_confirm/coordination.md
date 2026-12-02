# 193 지속 연구의 세션 간 검토

2026-10-26 사용자 요청으로 다른 로컬 세션과 논의하며 사용자 중단까지 연구를 계속한다. 회차 종료는 연구 종료가 아니다. night_v1 원자료와 과거 결정은 수정하지 않는다.

## Git/Jira 세션 01a172ac-e363-78a0-ad70-c0eea003b203

- Task=연구질문, run=탐색회차, trial=후보, attempt=재개/재시도, session=agy문맥, decision=채택판단을 분리한다.
- 실행 의존 snapshot·hash·dirty patch를 기록하고 전체작업트리의191/192나 .env를 혼입하지 않는다.
- validation16은 development_exposed, test4/최종평가 sealed. 후보예산·매칭·분할 고정.
- cascade가 후보생성에서 놓친 경계도 최종FN에 포함한다. 통과한 후보만의 점수를 전체 성능으로 보고하지 않는다.
- FP(카메라/조명/지속젓기)·FN(짧은투입/작은변화/가림)을 가설과 연결하되 사람검토 없이 원인을 확정하지 않는다.
- trial 선택 이유·반증조건·부모trial, 종료reason를 남긴다.

## 인프라/DB 세션 01a173aa-b1c3-7b82-b259-a96510dfe0b5

- warm cached-head와 cold 파일입력 속도를 분리한다. decode/sample/feature/transfer/head/postprocess/IO, RAM·VRAM, video초, hardware, cache hash를 기록한다.
- CPU/GPU 배치는 실제 측정 후 판단하고3클립 결과로 일반화하지 않는다.
- permissive 후보→전후문맥 확인 cascade는 proposal recall상한·conditional지표·전체P/R·RTF/꼬리비용을 같이 본다.
- 기존pipeline_run은완료시각필수/단일video이므로 queue/running용으로억지재사용하지 않는다. job/attempt→완료결과adapter 분리제안.
- CLI raw usage에서 cache_read_tokens>input_tokens 사례가 있으므로 의미 검증전 임의합산/절삭하지 않는다. 기존캐시hit는새model_call로세지않는다.

## 실행 계약

2차는 stage1 OOF 후보와 TRAIN 내부22/8 분할을 사용한다. 1차감사16은 이미노출자료로표시한다. 정답수정없음. 자원·호출한도는각회차기록하며 소진은전략전환의근거이지연구목표종료가아니다. 서버/네트워크/DB 변경권한으로 확대하지 않는다.
