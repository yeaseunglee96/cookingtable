# 검수 개발 자료의 제한된 모델 개선 비교

Jira S15P31E109-193 · 대표 Story -31 · Epic S1. [보고서](report.html)와 [원고](report.md), [회차 상태](summary.json), [검산](verification.json)을 확인한다.

고정모델 캐시/TCN CUDA 재현 완료, 보정 및 새 GPU 학습2조건 개선 미확인. 연구 전체 완료나 운영 승격이 아니다. 외부 API/agy/RunPod 호출0. 원본·검수 체크 변경0. 새 자료는 개별 reviewed:true만 사용했다.

과거 human_dev/research_stop.json을 보존하며 새 resume event로 연결했다. runs/diagnostic_v1과v2, calibration_v1은 실패 원본이다. diagnostic_v3, calibration_v2, trained_v1은 제한 phase 완료다. 같은 run ID는 재사용하지 않는다.

검증범위: 기존 특징16편과 참조 해시/마스크 재검증, actual media SHA8편·LFS pointer oid/size8편, 고정 TCN GPU 경계16/16 일치, LOGO 보정/학습. 새 원본 디코드·독립 최종평가·전체 RTF·checkpoint 재개 검증 없음.

fold checkpoint는 완료fold 증거이며 restart-only다. 진행 heartbeat RUNNING은 terminal 신호가 아니며 summary.json이 완료/process 영수증을 연결한다. artifact_manifest.json에 checkpoint/score12쌍과 protocol identity가 있다. 커밋/push/MR 미실행, 로컬 미공유.

후속 사용자 승인으로 논문 기반 회차를 추가했다. [최신 방법 보고서](method_report.html), summary_paper.json, paper_candidates.json, verification_paper.json을 확인한다. 초기 실패 보고서와 summary.json은 그대로 보존했다. 개발 내부 TSM 보충 F1+1.963pp/FP+31, 최종평가·승격 없음.

후속 사례/gate와가용8편 영상표현 비교를 보존했다: [사례 보고서](case_report.html), [영상 표현 보고서](video_report.html). 새사용자 AI100지시가 우선이며 Task200 전용경로에서 입력/분할 감사를 시작한다.16편linear계획은 미실행이다.
