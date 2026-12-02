# 앞서 사용자에게 전달한 이미지 보존

2026-10-26 사용자의 작업 중단·Git 업로드 요청에 따라 workspace `output/`에만 있던 기존 전달 이미지를 복사해 보존했습니다. 새 설계·서버 검사·정책 적용을 수행한 것이 아닙니다. PNG는 저장소의 기존 규칙에 따라 Git LFS로 관리합니다.

- [토스 공개 원칙 기반 작업 흐름 제안](toss-inspired-workflow.png): 2026-10-26 검토용 제안. 토스의 실제 내부 Git/Jira 절차가 아닙니다. 현재 팀 정책으로 채택·적용하지 않았습니다. 원본은 `output/toss-inspired-workflow-20261026/toss-inspired-robotable-workflow.png`.
- [전체 파이프라인 초기 검토안 v1](pipeline-review-v1.png): 2026-10-25 초안. 그림의 로컬 전용 PostgreSQL은 **AWS 서버 내부 주소**를 뜻하며 PC의 임시 DB를 운영 경로로 쓰는 제안이 아닙니다. 영상·데이터 이전이나 RunPod 사용을 실행하지 않았습니다. 원본은 `output/pipeline-review-20261025/robotable-full-pipeline-review-v1.png`.
- [Nginx 점검 당시 흐름](nginx-inspection-20261025.png): 2026-10-25 20:20 KST 점검 시점 스냅샷이며 현재 서버 상태를 보장하지 않습니다. 이후 진미리의 네트워크 추가 변경은 이 그림에 반영되지 않았습니다. 원본은 `output/aws-nginx-20261025/aws-nginx-pipeline.png`.

이후 공통 문서 폰트는 Pretendard로 확정했습니다. 이전 두 그림의 글꼴은 과거 산출물 원형을 보존한 것이며 새 양식의 글꼴 표준을 의미하지 않습니다. 새 문서는 P 공용 변환기와 Pretendard 내장을 사용합니다.

공개 원칙의 근거: [토스 문서 시스템](https://toss.tech/article/toss-frontend-ai-docs), [DRI](https://toss.im/tossfeed/article/directlyresponsible), [코드 리뷰](https://toss.tech/article/firesidechat_frontend_12).

## 기존 미추적 wave61 산출물

통합 정리 때 발견한 2026-10-21 Task90의 기존 미추적 파일 13개는 원형을 보존합니다. 목록·전체 바이트 해시는 [preexisting-wave61-inventory.json](preexisting-wave61-inventory.json)에 있습니다. 이번 세션에서 생성·재실행한 실험이 아니며, 과거 영수증의 running/waiting 값은 현재 실행 상태가 아닙니다.

특히 `predictions.jsonl.gz`는 gzip 끝 마커가 없는 부분 스트림이며 일반 gzip 전체 읽기에서 EOFError가 납니다. 원문을 복구·덮어쓰거나 성공 결과로 표시하지 않았습니다. 다른 선택 점수·로그도 새로 검증한 벤치마크로 승격하지 않습니다. 삭제 대신 당시 바이트를 Git에 보존하는 목적입니다.
