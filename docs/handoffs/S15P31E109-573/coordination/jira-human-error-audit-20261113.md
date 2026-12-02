# 2026-11-13 Jira와 휴먼 오류 QA 확인

06시경 이번 주 스프린트 59372에서 미완료 이슈 163건을 조회했다. 이 수치는 조회 시점·해당 스프린트에 한정되며 프로젝트 전체 미완료 수가 아니다. 본인 담당 139건을 분류하고 앱·QA·라벨·IR 관련 16건의 조건과 근거를 선별 대조했다. 163건 전부를 개별 감사한 것은 아니다.

## 상태를 바로잡은 작업

- [569](https://ssafy.atlassian.net/browse/S15P31E109-569): 폴더블 QA 준비를 위한 기능 조사·시나리오·격리 원칙·MR 연결이 범위다. 고정 조사 `18985b02aa`, 병합 커밋 `9e39f46f7b`이 확인된 origin/master의 조상. 이번에 새 병합을 하지 않았고 실제 기기 시험 [637](https://ssafy.atlassian.net/browse/S15P31E109-637)은 별도 미완료다. 조사 범위만 완료로 변경했다.
- [507](https://ssafy.atlassian.net/browse/S15P31E109-507): 의사결정 트리·자산·ZIP 공유와 검증의 기존 완료 조건을 확인했다. 공유 커밋 `61bcca7fa0a94b890a61df8a00cc546e1e27dc6c`은 확인된 origin/master의 조상이다. 원래 작업 브랜치는 원격 목록에서 확인되지 않았다. 팀 채택·실사용 평가·앱 구현은 범위 밖이며 자료 공유 범위만 완료로 변경했다.
- [502](https://ssafy.atlassian.net/browse/S15P31E109-502): HTML 발표 시안·연결 자산 공유 조건은 기존 기록상 완료. 원격 브랜치 HEAD `478451eafb9f1a5d38d6d5b8af96bd5a414b74ba`를 다시 fetch해 공유 커밋 `c58cc833d65c8ca91af0bac9858f04018091a8f6`이 조상임을 확인하고 시안 공유 범위만 완료 처리했다. 실제 업로드·판독·쇼츠·지급과 완성 발표는 미연결이다.
- [576](https://ssafy.atlassian.net/browse/S15P31E109-576)은 기존 Android 에뮬레이터 증거가 있으나 일부 실행 주체·각 화면 복원 조건이 명확하지 않아 완료로 바꾸지 않았다.

## 휴먼 오류 시험의 실제 범위

[595](https://ssafy.atlassian.net/browse/S15P31E109-595)의 기존 합성 기록에는 완료 버튼 빠른 두 번에 이벤트 1건, 같은 시각·역전된 종료 경계 차단, 체크 두 번의 원상태 복귀와 유효 구간 삭제·재선택이 있다. 해당 회차의 개별 실행자와 코드 버전은 미확인이다. [593](https://ssafy.atlassian.net/browse/S15P31E109-593)은 수락·수정·의견·재라벨 요청과 재시도를 합성 격리 환경에서 확인했다. [700](https://ssafy.atlassian.net/browse/S15P31E109-700)·[720](https://ssafy.atlassian.net/browse/S15P31E109-720)은 계정 전환과 늦은 응답/재전송, [721](https://ssafy.atlassian.net/browse/S15P31E109-721)은 신청 중 반복 조작·응답 유실·계정 전환을 합성 환경에서 검증했다. [729](https://ssafy.atlassian.net/browse/S15P31E109-729)은 잘못 이해할 수 있는 분할 문구를 중간 분할 안내로 수정했다.

이는 실제 사람의 모든 실수를 다룬 사용성 평가가 아니다. 실기기에서 파일 선택 취소·재선택, 잘못 촬영한 영상, 권한·네트워크 변경, 실제 OAuth 계정 전환, 중단·복귀와 다양한 사용자의 오해는 여전히 별도 확인이 필요하다. 합성 오류 응답과 실제 운영 실패를 구분한다.

## 실제 남은 작업

우선 사용자 경로와 데이터 무결성: [591](https://ssafy.atlassian.net/browse/S15P31E109-591) 일반 동의의 공개 전 실제 복구·기존 자료 회귀, [609](https://ssafy.atlassian.net/browse/S15P31E109-609) Android 원조건, [636](https://ssafy.atlassian.net/browse/S15P31E109-636) OS 파일선택 취소·재선택, [637](https://ssafy.atlassian.net/browse/S15P31E109-637) 폴더블, [638](https://ssafy.atlassian.net/browse/S15P31E109-638) iPhone Safari, [598](https://ssafy.atlassian.net/browse/S15P31E109-598) 동일 조건 실제 원가 비교가 남았다. [694](https://ssafy.atlassian.net/browse/S15P31E109-694)의 긴 판독 대기는 모진성 담당이며 원인·수정이 미확정이다. [573](https://ssafy.atlassian.net/browse/S15P31E109-573)·[574](https://ssafy.atlassian.net/browse/S15P31E109-574)·[679](https://ssafy.atlassian.net/browse/S15P31E109-679)은 통합·운영·기기 경계가 남아 있다.

기존 앱·운영 도구 작업 566–568·570·537은 일부 격리 근거가 있으나 각 이슈의 전체 완료 조건이 충족됐다고 확인되지 않았다. 연구·데이터 12·543·545 등과 타 담당자 업무도 이 QA 회차만으로 완료를 주장하지 않는다. 이 우선순위는 사용자 목표와 확인된 위험을 기준으로 한 판단이며 새 유료 모델 작업이나 운영 변경 권한이 아니다.
