# Git 운영 — 필수 MR 리뷰 폐지

2026-10-19부터 MR과 리뷰는 선택 사항으로 운영합니다. 논문·방법론·영상 라벨 모두 팀원이 직접 push할 수 있도록 하고, 자동 리뷰어 배정과 `[지식공유]` 댓글·60자 제한·필수 리뷰 검사를 폐지합니다.

## 적용 상태

- 이 PC의 `Robotable-E109-ResearchReview` 예약 작업은 중지하고 비활성화했습니다.
- `.gitlab/review_policy.json`의 `enabled`는 `false`입니다. 서비스는 비활성 설정에서 토큰을 읽거나 GitLab에 접근하지 않으며, 설치 스크립트도 재설치를 거절합니다.
- 기존 처리 코드와 배정·댓글 이력은 보존합니다. MR 템플릿은 선택형 안내로 변경했습니다.
- GitLab 서버 설정은 로그인된 Maintainer 세션에서 적용했습니다. `master`의 push·병합 권한은 **Developers + Maintainers**이며, 필수 파이프라인 검사를 해제하고 리뷰 전용 CI 설정 경로를 비웠습니다. 팀원 5명의 Developer 권한도 확인했습니다.

## 적용한 GitLab 서버 설정

프로젝트: [S15P31E109](https://lab.ssafy.com/s15-final/S15P31E109)

1. Settings → Repository → Protected branches에서 `master`의 **Allowed to push and merge**와 **Allowed to merge**를 **Developers + Maintainers**로 변경합니다. 기존 팀원 역할을 올리지 않아도 직접 push와 선택한 MR 병합이 가능합니다.
2. Settings → Merge requests → Merge checks의 **Pipelines must succeed**와 필수 discussion 해결 조건을 해제하고, 별도 필수 approval rule이 있으면 제거합니다.
3. Settings → CI/CD → General pipelines의 **CI/CD configuration file**에서 `.gitlab/research-review-external.yml@s15-final/S15P31E109:policy/research-review`를 지워 기본 경로로 되돌립니다.
4. 열려 있는 MR에 기존 `research-review/MR-번호` 대기 검사가 있어도 필수 파이프라인 조건 해제 후에는 병합을 막지 않는지 확인합니다. 과거 리뷰와 댓글은 보존합니다.

강제 push 허용이나 저장소 공개, 팀원 역할 변경은 필요하지 않습니다. 기존 Git LFS 훅과 다른 사람의 작업은 유지합니다.

변경은 일반 commit/push로 공유합니다. 각 PC에 구형 자동 리뷰 서비스가 있다면 아래 명령으로 중지하고 비활성화합니다.

```powershell
Disable-ScheduledTask -TaskName 'Robotable-E109-ResearchReview'
Stop-ScheduledTask -TaskName 'Robotable-E109-ResearchReview'
```

GitLab 설정 참고: [보호 브랜치](https://docs.gitlab.com/user/project/repository/branches/protected/), [MR 설정](https://docs.gitlab.com/user/project/merge_requests/), [CI 설정 경로](https://docs.gitlab.com/ci/pipelines/settings/#specify-a-custom-cicd-configuration-file).
