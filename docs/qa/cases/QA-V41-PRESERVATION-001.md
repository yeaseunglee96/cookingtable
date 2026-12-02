# QA-V41-PRESERVATION-001 · 기존 동의와 평가 경계 보존

[Jira 718](https://ssafy.atlassian.net/browse/S15P31E109-718)의 격리 DB 범위 완료. 합성 V40 데이터 8개 테이블은 V41 전후 동일했고 평가 학습 제외·일반 대조, 종이와 참여 플래그 기본 off를 확인했다. 합성 삭제 메서드 후 tombstone과 최신 학습 동의 false도 확인했다. 격리 JUnit 1개 통과.

[환경·절차·시험 코드·결과](../../handoffs/S15P31E109-718-v41-paper-evaluation/README.md), 커밋 `e98f1fb3ad`. 실제 HTTP 삭제·물리 파일 정리·운영 DB·별도 IR 결합은 미검증이다. 이 결과는 [591](QA-CONSENT-001.md) 전체나 실제 공개 복구의 완료가 아니다.
