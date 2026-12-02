# 운영 후보 반영과 실제 백업 복원 결과

2026-11-12 사용자 승인으로 app/auth 후보를 운영에 반영했다. 후보 소스는 `e298db0241` (기준 master `ed4441fd88e2`), 원격 브랜치 `fix/S15P31E109-573-deploy-reconcile`다. 639의 기존 기록 삭제 V26을 보존하고 미배포 검수 migration을 V27~V33으로 배치했다. auth는 V4~V5다. Jira 573 댓글 325352, 325353, 325360, 325366, 325370에 과정과 한계를 기록했다.

## 사전 확인과 후보 시험

이전 관측 app V20과 달리 실제 운영 app은 V26 `record tombstone`이었고 기존 573의 V26 `review sessions`와 충돌해 즉시 반영을 중단했다. 운영 JAR에 포함된 V26의 SHA-256 `6bd8afc61c66e20acd25e873cbcf8c02e972f0c6511fc55c5a84b8e56175bc98`는 master 639 원본과 일치했다. JAR manifest에는 정확한 전체 소스 커밋이 없어 전체 일치를 주장하지 않는다.

고정 후보 app 전체 시험 240개 중 실패·오류 0, skip 12; auth 33개 전부 성공. 경로를 지정해 별도 실행한 백업·프레임 시험 4개와 합성 100명 검수·코호트 시험 2개도 성공했다. 100명 시험은 합성 데이터이며 업로드·프레임 처리의 운영 부하를 나타내지 않는다. 수동 실행 대상과 환경 조건으로 생략된 다른 전체 시험을 모두 통과한 것으로 바꾸어 말하지 않는다.

- app JAR SHA-256 `2040716c30a98e8d25e335e8afef19894312100c1ede2f134e753cbc0d058bdb`
- auth JAR SHA-256 `0c64b706648873cce94e19cde85cc2efb2026de0e2aca5ad900f82fe9f06deb5`
- 이전 app JAR SHA-256 `77200a579f67f11f1806808e5b5497db647d63e0e3e975a27d86122bdda553e0`
- 이전 auth JAR SHA-256 `bb66e2477fe32e1f6ad15571f85b087d594a79d4948cd7e5014392413584eb04`

실제 운영 DB 백업을 별도 PostgreSQL cluster의 독립 네트워크 namespace에 복원했다. 외부 route가 없는 상태에서 후보로 app V26→V33, auth V3→V5를 성공 적용했다. 동영상 export 경로·request-service·메일·리워드는 끄고, 임시 서명키와 합성 사용자만 사용했다. 기존 기록 삭제 후 재전송 410, 후기 동의·철회, 검수 시작·수락·멱등 재시도를 확인했다. 첫 시도는 합성 닉네임 길이 오류로 실패하여 짧은 새 합성 사용자로 재시도했다. 이전 JAR도 변경된 격리 스키마에서 기동했고 이전 app의 기록 삭제·재전송을 확인했다. 이는 실사용자 OAuth, 모든 복귀 동작이나 실제 모델 호출 검증이 아니다.

## 최종 백업과 운영 전환

전환 직전 운영 JAR, 설정, 서명키가 먼저 보관한 asset archive와 일치함을 다시 확인했다. 08:02:54~08:03:52 KST 경 app은 중지 후 기동을 완료했고 auth는 08:02:54~08:03:46 경 중지 후 기동을 완료했다. systemd 기록의 서비스 시작과 Spring 준비 시각을 기준으로 한 값이며 사용자별 체감 중단 시간은 측정하지 않았다. 두 서비스 중지 후 운영 DB 연결이 0인 것을 확인해 각 DB 최종 백업을 새로 만들고, **그 최종 백업 각각도** 별도 격리 DB에 실제 복원해 app V26/auth V3을 확인한 뒤 후보를 설치했다.

최종 백업은 운영 호스트의 root 전용 0700 디렉터리 `/root/robotable-573-backup-svtw9dlg/final-20261111230256`에 0600 암호화 파일로 보존했다. AES-256-CBC/PBKDF2 키는 별도 root 전용 0700 디렉터리에 있고, 초기 archive에는 기존 JAR, 서비스 env/unit, 설정된 서명키도 포함한다. 파일 해시와 archive 복호화 목록을 확인했다. 암호화 파일과 키가 같은 호스트에 있으므로 독립 호스트 재해 백업은 아니다. 비밀·개인 데이터는 저장소에 올리지 않았다.

- 최종 app DB 암호화 백업 SHA-256 `79e0767c9739a74c78eed7f52cbdcbacfc32a83e66948e85715237ee6eea9ed9`
- 최종 auth DB 암호화 백업 SHA-256 `3b265cac1a8ae238e464b66dc83dc6f93b9c101ad26b11bbdce2bc9eab7e3594`
- 선행 서비스 자산 archive SHA-256 `0d36e28c4a9ba25a91e99e1e70734a2d170294c89ea1907e312ef8518c854f3d`

운영 Flyway는 app V33, auth V5 성공. 두 systemd 서비스 active, 외부 `https://k15e109.p.ssafy.io/api/auth/healthz`는 200과 database/signing_key OK, `/api/auth/email/capabilities`는 200과 enabled=false, `/api/app/v1/me/usage-consents`와 검수 조회는 무인증 401이었다. 무인증 401은 인증 사용자의 검수·동의 성공을 입증하지 않는다. `READ_TOTAL_DAY=10`, `READ_PER_USER_DAY=10` 유지, SMTP 설정 미지정·비활성, 모델 경로·유료 호출 및 예산은 변경하지 않았다. 따라서 100명의 신규 AI 판독 가능을 보장하지 않는다.

## 복귀와 인수

기존 JAR은 같은 root 전용 백업 영역에 별도 보존했다. 장애 시 먼저 신규 쓰기와 외부 전달을 안전하게 중단하고 백업 이후 생긴 가입·검수·동의 이벤트 및 outbox를 보존한다. 이전 JAR을 새 스키마에 기동하는 기본 격리 시험은 통과했지만 모든 기능의 복귀를 보장하지 않으므로 상태를 확인하며 복귀한다. DB 백업 복원은 그 이후의 사용자 데이터 유실을 일으키므로 시점과 보존·재적용을 판단한 뒤에만 실시한다. Flyway 이력 수정·repair·버전 생략은 복구 절차가 아니다.

시험용 namespace의 JAR 4개와 PostgreSQL은 소유 PID·경로 확인 후 정상 종료했다. 격리 DB 디렉터리 `/var/lib/postgresql/robotable-573-isolated-jpfjfv7_`, 백업, 키 및 원본 JAR은 보존했다. 운영 서비스는 종료 후에도 active로 재확인했다. 개인정보가 포함된 격리 복원본의 접근·보존 기한과 암호화 백업의 별도 장소 보관은 운영 담당자가 후속 결정해야 한다.
