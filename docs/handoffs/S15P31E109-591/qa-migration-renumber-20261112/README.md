# 마스터 V34와 모집 평가 마이그레이션 정렬

master `8133a1b8557ab389c5fc0fe70b1930da975664e0`의 `V34__record_cover.sql`을 두 작업 트리에 동일 바이트로 반영했다. 미적용 브랜치의 `review_revision_audit`, `review_retry_chain`, `recruitment_reward_policy`, `evaluation_media_policy`는 순서대로 V35~V38로 이름만 바꿨다. 두 트리에서 SQL 내용은 기존 고정 HEAD와 줄바꿈을 정규화해 비교했을 때 동일하고 버전 중복은 없다. V1~V33의 실제 파일 32개도 master와 정규화 비교해 모두 같으며, V19 공백은 기존 그대로다. `RewardCheck.name` OpenAPI enum에 `G1_recruitment_basis`를 추가했다.

2026-11-12 16:39~16:42 KST, Windows JDK 17.0.19·로컬 임베디드 PostgreSQL에서 통합 트리의 모집 1개·업그레이드 2개와 IR 트리의 집계 1개가 통과했다. 모집 적용 전 기준을 V36으로 맞췄고, master V34까지만 적용한 새 격리 DB에 합성 대표 사진을 넣은 뒤 V38로 올려 사진 바이트가 보존되는 것도 확인했다. [결과 XML](results.xml)은 시험명과 시간만 포함한다. 각 트리의 `services/app-service`에서 CPU와 힙을 제한하고 순차 실행했다.

```powershell
$env:JAVA_HOME='C:/Users/SSAFY/tools/jdk-17.0.19+10'
$env:Path="$env:JAVA_HOME/bin;$env:Path"
$env:MAVEN_OPTS='-XX:ActiveProcessorCount=2 -Xmx768m'
$env:JAVA_TOOL_OPTIONS='-XX:ActiveProcessorCount=2 -Xmx768m'
./mvnw.cmd -q '-Dtest=RecruitmentRewardIntegrationTest,RecruitmentRewardUpgradeTest' test # 통합 트리
./mvnw.cmd -q '-Dtest=RewardIrIntegrationTest' test # IR 트리에서 별도 실행
```

첫 실행은 Maven이 옛 이름의 파일을 `target/classes/db/migration`에 남겨 V34가 중복된 탓에 실패했다. 두 트리에서 해당 생성물의 다음 네 파일만 경로 확인 후 `Remove-Item -LiteralPath`로 제거하고 재실행했다. 오래된 빌드 산출물이 없는 별도 빌드 디렉터리를 사용하거나 같은 파일을 정리해야 재현할 수 있다.

```powershell
$migrationDir = Join-Path (Get-Location) 'target/classes/db/migration'
@('V34__review_revision_audit.sql','V35__review_retry_chain.sql','V36__recruitment_reward_policy.sql','V37__evaluation_media_policy.sql') | ForEach-Object {
  $file = Join-Path $migrationDir $_
  if (Test-Path -LiteralPath $file) { Remove-Item -LiteralPath $file }
}
```

이전 브랜치의 V34~V37을 이미 적용한 개인 로컬 DB가 새 번호와 자동 호환된다는 뜻이 아니다. 그런 이력을 repair·변경·삭제하지 않았고 호환 여부는 미검증이다. 과거 고정 커밋의 시험 증거는 그대로 둔다. 마지막 직접 확인한 운영 버전은 V33이며 현재 운영 상태를 새로 확인하지 않았다. 운영 DB 조회·배포·병합·유료 호출은 하지 않았다.
