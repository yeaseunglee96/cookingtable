# 모바일 앱 목록 화면 페이지 나누기(무한 스크롤) 점검 — 2026-11-17

- 대상: 팀 저장소 `S15P31E109`의 `origin/master` = `7a9f407671` (Merge `fix/S15P31E109-896-cover-art-stream`). 읽기 전용 점검이며 코드는 바꾸지 않았다.
- 범위: 앱 `apps/cooking_app`(Expo/React Native + react-native-web), 앱 서버 `services/app-service`(Spring), 운영 화면 `tools/admin_dashboard`.
- 목표 패턴: 모바일 앱의 **무한 스크롤**. 즉 `FlatList`가 화면 근처 줄만 그리고(가상화), 끝에 가까워지면(`onEndReached`) 다음 묶음을 붙인다. 데이터가 서버에 있으면 서버도 "다음 묶음"을 커서로 나눠 줘야 한다.
- 용어
  - **ScrollView+map**: 배열 전체를 한 번에 그리는 방식. 항목이 늘면 처음 그리는 시간·메모리(특히 사진 썸네일)가 항목 수에 비례해 는다.
  - **클라이언트 쪽 창 그리기(windowing)**: 데이터는 이미 휴대폰에 다 있고, `FlatList`로 보이는 부분만 그리는 것. 서버 변경 없음.
  - **서버 커서 페이지**: 서버가 `limit`개씩 주고 다음 시작점(`next_cursor`)을 함께 준다. `OFFSET` 대신 마지막 항목의 정렬 키(예: `(created_at, id)`)로 이어 읽는 keyset 방식을 권한다(중간에 항목이 추가·삭제돼도 중복·누락이 적음).

## 1. 한눈에 보기

| 화면 | 파일:줄 | 그리는 방식 | 전부 한 번에? | 데이터 출처 | 서버 페이지 인자 | 현실적 최대 | 위험 | 권고 |
|---|---|---|---|---|---|---|---|---|
| 둘러보기 | `src/app/(tabs)/explore.tsx:181-209` | FlatList(가상화, 20개씩 추가) | 아니오 | 휴대폰 안(내 기록 + 앱에 든 팀 영상 9편 `lib/feed.ts`) | 해당 없음(서버 목록 없음) | 지금: 내 기록 수 + 9 | 지금 L / 서버 전환 시 **H** | 서버 커서 + onEndReached (§3.1) |
| 내 요리 › 모든 기록 | `src/app/(tabs)/me.tsx:156` (바깥 `ScrollView` 164) | ScrollView+map, 줄마다 사진 | **예** | 휴대폰 AsyncStorage(`useApp().data.records`) | 해당 없음 | 상한 없음(매일 찍으면 1년 365개) | **M→H**(기록이 쌓일수록) | 클라이언트 FlatList 창 그리기 (§3.2) |
| 내 요리 › 그날 요리 시트 | `me.tsx:259-260` | Sheet 안 ScrollView+map | 예 | 휴대폰 | 해당 없음 | 하루 몇 개 | L | 유지 |
| 내 요리 › 달력·배지·미션 | `me.tsx:123-135`, `226-251`, `254` | 고정 개수 | — | 휴대폰·고정 목록 | — | 한 달 31칸, 배지 고정 | L | 유지 |
| 홈 › 최근 기록 | `src/app/(tabs)/index.tsx:60`, `122` | map, 최근 2~3개만 | 아니오(slice) | 휴대폰 | — | 3 | L | 유지 |
| 주간 랭킹 | `src/app/ranking.tsx:82`, `169` | ScrollView+map | 예(최대 20+나) | 서버 `GET /ranking/weekly?scope=all` (`lib/appsvc.ts:321`) | `limit`(기본 20, 1~100) 있음, 커서 없음 (`AppApi.java:466-495`) | 20 | L | 유지(상위 N 설계가 맞음) |
| 포인트 › 내역 | `src/app/points.tsx:129-146` | ScrollView+map | 예 | 서버 `GET /rewards/me` (`appsvc.ts:374-379`) | 없음. SQL에서 영상 50·추가 리워드 50·받기 20개로 **잘라냄** (`RewardApi.java:76-88`) | 사용자당 수십~수백 | **M**(조용한 누락) | 서버 커서 + "더 보기"/onEndReached (§3.3) |
| 포인트 › 리워드 신청 | `src/components/RewardApply.tsx:37`, `223` | map(포인트 화면 ScrollView 안) | 예 | 휴대폰 기록 − 서버 `submissions` | 위와 같음(50개 제한이 "이미 낸 것" 판정에 쓰임) | 기록 수만큼 | M | 클라이언트에서 줄 수 줄이기 + 판정용 서버 값 분리 (§3.3) |
| 운영자(admin) › 심사 | `src/app/admin.tsx:89`, `113` (`ScrollView` 40) | ScrollView+map | 예 | 서버 `GET /admin/rewards/review` (`appsvc.ts:407`) | 없음. `ORDER BY submitted_at LIMIT 100` + 줄마다 검사결과 쿼리 1번(N+1) (`RewardAdmin.java:86-97`) | 대기열 길이 | M | 서버 커서 + "더 보기" (§3.4) |
| 운영자 › 받기 | `admin.tsx:159`, `179`, `184` | ScrollView+map | 예 | 서버 `GET /admin/rewards/payouts?state=` (`appsvc.ts:411`) | `state`만. `ORDER BY requested_at LIMIT 200`(오래된 것부터) (`RewardAdmin.java:161-165`) | "보냄(paid)" 탭은 계속 늚 | **M**(200건 넘으면 최신 건이 안 보임) | 서버 커서 + 정렬 방향 정리 (§3.4) |
| 운영자 › 추가 리워드 | `admin.tsx:248`, `314` | ScrollView+map | 예 | 서버 `GET /admin/rewards/bonuses?state=` (`appsvc.ts:415`) | `state`만. `ORDER BY decided_at DESC LIMIT 200` (`RewardAdmin.java:227-234`) | 수십~수백 | L~M | 서버 커서 + "더 보기" (§3.4) |
| 운영자 › 근거 보기 | `admin.tsx:290`, `295` | map | 글 5개만 그림 | 서버 `GET /admin/rewards/users/{id}/evidence` | 글 `LIMIT 50`, 추가 리워드는 **제한 없음** (`RewardAdmin.java:241-250`) | 한 사람 몫 | L | 유지 |
| 모집 참여 › 제출 영상 선택 | `src/app/participation.tsx:44`, `183-188` | ScrollView+map | 예 | 휴대폰 기록(신청 이후 것만) + 서버 `/participation/me` | 없음, 신청 1~3편 범위 (`ParticipationApi.java:84-100`) | 몇 개 | L | 유지 |
| 영상 분석 상태 | `src/app/analysis-status.tsx:131-153` | ScrollView, 요청 1건 | — | 휴대폰 포인터 + 서버 | — | 1 | L | 유지 |
| 레시피 카드·보기·공유·표지·장면 고르기 | `card.tsx:387`, `watch/[key].tsx:63`, `share/[kind].tsx:281`,`337`, `components/CoverSheet.tsx:18`, `components/FramePick.tsx:9-20` | map | 예 | 한 기록의 단계·사진 | — | 단계 수(대개 ≤10), 장면 5개 고정 | L | 유지 |
| 설정·계정·내 목소리·로그인 등 | `settings.tsx:310`, `account.tsx:38`, `myvoice.tsx:90`… | ScrollView(폼) | — | — | — | 고정 | L | 유지 |

운영 웹 화면(`tools/admin_dashboard`, 모바일 앱 아님):

| 화면 | 근거 | 서버 제한 | 위험 | 권고 |
|---|---|---|---|---|
| 오류 묶음 | `tools/admin_dashboard/errors_view.js:111` → `GET /api/app/v1/admin/error-reports?days=14` | `days`만, `LIMIT 200` 묶음 + 묶음당 최근 5건 (`ErrorReports.java:210-236`) | L | 유지(14일 창 + 200 상한이면 충분, 넘칠 때 "200개만 보임" 표시 정도) |
| 모집 현황 | `tools/admin_dashboard/recruitment.js:4-7` → `/admin/api/participation` → `DashboardParticipation.java:53` → `ParticipationPrivacy.java:112-156` | 없음(LIMIT 없음) | L | 유지(모집 정원으로 크기가 묶임). 정원을 크게 늘리면 그때 커서 |
| 개요·라벨링·작업·통계 | `overview_view.js:118`, `labeling_view.js:87`, `jobs_view.js:92`, `stats_view.js:109` | 정적 `live/*.json` 파일 | L | 범위 밖(서버 API 아님) |

## 2. 주요 발견

1. **무한 스크롤이 실제로 있는 화면은 둘러보기 하나뿐**이다(`explore.tsx:197-202`: `onEndReached`, `initialNumToRender=10`, `windowSize=7`). 다만 S15P31E109-892 주석(`explore.tsx:3-6`, `lib/explorelist.ts:1-3`)대로 "다음 20개"는 이미 휴대폰에 있는 배열에서 더 그리는 것이고, 서버에는 둘러보기용 목록 API가 아직 없다.
2. **내 요리 › 모든 기록**은 휴대폰에 쌓인 기록 전부를 `ScrollView` 안에서 한 번에 그린다(`me.tsx:156`). 줄마다 `Photo` 썸네일을 띄우므로(`me.tsx:331`) 기록이 수백 개가 되면 탭을 열 때 느려지고 메모리를 많이 쓴다. 앱에 기록 개수 상한은 없다(`lib/limits.ts`는 영상 크기·길이만 제한). 이 화면은 데이터가 이미 휴대폰에 있으므로 서버 페이지가 아니라 `FlatList` 창 그리기로 충분하다.
3. **서버 쪽 "잘라내기만 하고 다음을 줄 수 없는" 목록**이 네 곳 있다. 사용자는 잘린 사실을 알 수 없다.
   - `/rewards/me`: 영상 제출 50, 추가 리워드 50, 받기 20개(`RewardApi.java:80`, `85`, `88`). 앱은 이 셋을 합쳐 최신순 "내역"을 만든다(`lib/cashpoints.ts:102-110`). 세 목록의 잘림 길이가 달라, 받기가 잦은 사람은 오래된 구간에서 받기 줄이 빠진 채 영상 줄만 남는다. 또 `RewardApply`는 이 50개로 "이미 낸 기록"을 판정한다(`points.tsx:127`, `RewardApply.tsx:37`). 51번째 이전에 낸 기록은 화면에 다시 "신청" 대상으로 보일 수 있다. 서버는 같은 기록의 재제출을 기존 제출로 돌려주므로(`RewardApi.java:155-158`) 돈이 두 번 나가지는 않지만, 화면이 사실과 다르게 보인다.
   - 운영자 받기 목록은 **오래된 순**으로 200개(`RewardAdmin.java:164`)라 "보냄(paid)"처럼 계속 늘어나는 탭은 200건이 넘으면 최근 건이 보이지 않는다. 화면 제목의 "N건"(`admin.tsx:179`)도 실제 총수가 아니라 200에서 멈춘다.
   - 운영자 심사 대기열은 오래된 순 100개(`RewardAdmin.java:94`)인데, 작업 대기열이라 순서 자체는 맞다. 다만 줄마다 검사결과를 따로 조회해(N+1, `RewardAdmin.java:95`) 100줄이면 쿼리 101번이 나간다.
4. **랭킹은 이미 맞게 설계**돼 있다. 서버가 `limit`(기본 20, 최대 100)으로 상위 N과 "나"를 따로 준다(`AppApi.java:468`, `491-495`). 무한 스크롤 대상이 아니다. 단, 서버의 `ranks()`는 그 주 전체 순위를 매번 메모리로 읽는다(`AppApi.java:439-452`, 줄마다 하위 쿼리 2개). 사용자가 많아지면 페이지 문제가 아니라 계산 비용 문제가 되므로 별도 과제로 둔다.
5. `GET /records`(`AppApi.java:252-280`)는 내 기록 전체를 LIMIT 없이 돌려준다. 화면 목록이 아니라 기기 간 동기화용이다(`appsvc.ts:194`, `participation.tsx:132`). 무한 스크롤 대상은 아니며, 기록이 수천 개가 되면 `?since=<updated_at>` 같은 증분 동기화를 검토한다.
6. `GET /follows/counts`(`AppApi.java:583-589`)는 모든 카드의 따라 한 수를 한 번에 `GROUP BY`로 돌려준다. 둘러보기가 서버 영상을 무한히 읽게 되면 이 맵도 영상 수만큼 커진다. 서버 목록 항목 안에 `follow_count`를 넣는 편이 맞다(§3.1).

## 3. 화면별 권고와 추가할 API

### 3.1 둘러보기 — 서버 커서 + onEndReached (다른 사람 영상 전환 시 필수)

지금 구조(`explore.tsx:69`, `76-78`)는 전체 배열을 손에 쥔 뒤 거르고(종류 칩·검색) 정렬하고 앞에서 `shown`개를 자른다. 서버 영상으로 바꾸면 이 세 단계를 서버로 옮겨야 한다. 휴대폰이 전부 받은 뒤 거르면 페이지를 나누는 의미가 없다.

제안 계약:

```
GET /api/app/v1/feed/videos?limit=20&cursor=<불투명 문자열>&sort=base|short|steps|popular&kind=<KIND_CHIPS 값>&q=<검색어>
200 {
  "items": [ { "key", "dish", "by", "duration_s", "step_count", "steps"?, "cover_url", "video_url"?, "follow_count", "created_at" } ],
  "next_cursor": "<불투명 문자열>" | null     // null = 끝 ("모든 영상을 다 봤어요")
}
```

- `limit`: 기본 20(`lib/explorelist.ts`의 `PAGE_SIZE`와 같게), 서버 상한 50.
- `cursor`: 정렬 키 + 동점 처리용 id를 base64로 묶은 값. 정렬별 keyset:
  - `base`(올린 순): `(created_at DESC, id DESC)` → `WHERE (created_at, id) < (?, ?) ORDER BY created_at DESC, id DESC LIMIT ?+1`
  - `short`: `(duration_s ASC, id ASC)`
  - `steps`: `(step_count DESC, id DESC)`
  - `popular`: `(follow_count DESC, id DESC)`. 따라 한 수는 바뀌므로 페이지 사이에 순서가 흔들릴 수 있다. 응답 키로 중복을 버리는 처리를 앱에 둔다.
  - `LIMIT limit+1`로 한 개 더 읽어 다음 페이지가 있는지 판단한다(총수 `count(*)`를 매번 세지 않음).
- `kind`: 지금은 `lib/dishkind.ts`의 `matchKind`가 요리 이름 글자로 앱에서 판정한다. 서버에서 거르려면 같은 규칙으로 계산한 `dish_kind` 열을 저장 시점에 넣거나 규칙을 서버로 옮겨야 한다. 두 규칙이 갈라지지 않게 한쪽만 기준으로 정한다.
- `q`: 지금은 공백을 무시한 부분 일치(`explore.tsx:67-68`). 서버도 공백을 뺀 이름 열에 `ILIKE`나 trigram 색인을 둔다.
- 머리글의 "모두의 요리 영상 N개"(`explore.tsx:139`)는 페이지 방식에서 총수를 알 수 없다. 응답에 근사치 `total_estimate`를 넣거나 문구에서 개수를 뺀다.
- 색인: `(created_at DESC, id DESC)`, `(duration_s, id)`, `(step_count DESC, id DESC)`. 공개 대상 조건(예: 공개 동의·삭제 안 됨)을 부분 색인 조건으로 둔다.
- 앱 쪽 변경:
  - `useInfiniteQuery`나 직접 구현으로 페이지 배열 `pages[]`와 `nextCursor`를 둔다. `loadMore`(`explore.tsx:120`)에 "읽는 중" 깃발을 둬 `onEndReachedThreshold={1}`이 연달아 불러도 한 번만 요청하게 한다. 응답 키로 중복을 버린다.
  - 칩·검색·정렬을 바꾸면(`refine`, `explore.tsx:118`) 커서를 버리고 첫 페이지부터 읽는다. 검색 입력은 300ms 정도 늦춰 보낸다.
  - 보던 자리 되살리기(`left`, `explore.tsx:33`, `90`)는 지금 `shown` 숫자만 기억한다. 서버 방식에서는 받은 페이지들과 커서도 같은 모듈 바깥 저장소에 둬야 돌아왔을 때 다시 읽지 않는다.
  - 내 기록은 휴대폰에 있고 남의 영상은 서버에 있다. 정렬이 섞인 한 목록으로 합치면 커서가 두 개가 된다. "내 영상" 묶음은 따로 두고 서버 피드만 무한 스크롤하거나, 공개한 내 영상은 서버 피드에 포함시키는 것 중 하나를 고른다(제품 결정 필요).
  - `followCounts()`(`explore.tsx:75`)는 항목 안 `follow_count`로 대체한다.
- 전제: 지금 서버는 "영상은 휴대폰을 떠나지 않는다"(`AppApi.java:250` 주석)는 원칙이다. 서버에 있는 영상은 평가용(`record_video.purpose='evaluation'`)뿐이다. 다른 사람에게 영상을 보여 주려면 공개 동의·공개 저장소·삭제 반영이 먼저 정해져야 한다. 이는 페이지 나누기보다 앞선 결정이다.

### 3.2 내 요리 › 모든 기록 — 클라이언트 FlatList 창 그리기

- 데이터는 이미 휴대폰에 다 있으므로 서버 API는 필요 없다.
- 바깥이 `ScrollView` 하나(`me.tsx:164`)라서 그 안에 `FlatList`를 넣으면 가상화가 꺼지고 경고가 난다. 화면 전체를 `FlatList` 하나로 바꾼다. 점수·통계·레벨·달력은 `ListHeaderComponent`로, 배지·미션은 `ListFooterComponent`로 둔다. 둘러보기(`explore.tsx:181-209`)와 같은 구조다.
- 넓은 화면(600 이상)의 좌우 두 단 배치(`me.tsx:172-222`)는 한 `FlatList`로 그대로 옮기기 어렵다. 넓은 화면에서는 오른쪽 단만 `FlatList`로 두고 왼쪽 단은 고정하는 식으로 나눈다.
- 검색창 키보드 처리(`liftSearch`, `me.tsx:139-145`)는 `scrollToOffset`으로 바꾼다.
- `initialNumToRender≈10`, `windowSize≈7`. 둘러보기와 같은 20개씩 추가(`explorelist.ts` 재사용)와 "맨 위로" 버튼을 함께 쓰면 일관된다.
- 기록 수가 아직 작으니 우선순위는 중간이다. 다만 둘러보기를 서버로 옮길 때 같은 컴포넌트·도우미를 함께 정리하면 비용이 적다.

### 3.3 포인트 내역 — 서버 커서(합친 하나의 시간순)

지금 `/rewards/me` 하나가 잔액·캠페인·결제수단·세 목록을 모두 돌려준다. 목록만 떼어 커서 엔드포인트를 둔다.

```
GET /api/app/v1/rewards/me/history?limit=20&cursor=<불투명>
200 { "items": [ { "kind": "video|bonus|payout", "id", "at", "state", "amount", "until"?, "client_id"? } ],
      "next_cursor": "..." | null }
```

- 서버에서 세 표를 `UNION ALL`해 `(at DESC, kind, id)` keyset으로 자른다. 그래야 합친 시간순에 구멍이 생기지 않는다(지금은 50/50/20으로 따로 잘라 앱에서 합침).
- 색인: `reward.submission(user_id, submitted_at)`은 이미 있다(`V11__reward.sql:49`). `reward.payout(user_id, requested_at)`과 `reward.bonus(user_id, decided_at)`은 이번 점검에서 색인을 찾지 못했으니 추가를 검토한다.
- `/rewards/me`의 요약(`summarize`, `lib/cashpoints.ts:86-98`: 심사 중 개수·가장 빠른 확정일)은 잘린 목록으로 계산하지 말고 서버가 `in_review_count`, `next_release_at`으로 직접 준다.
- `RewardApply`의 "이미 낸 기록" 판정(`points.tsx:127`)은 내역 페이지에 기대지 말고 `GET /rewards/me/submitted-ids`(client_id 목록, 사용자당 많아야 수백)나 신청 후보 기록 id로 묻는 방식(`POST /rewards/me/submission-states {client_ids:[...]}`)으로 분리한다.
- 화면: `points.tsx`는 위쪽 카드가 많은 ScrollView다. 내역만 길어지므로 (a) 페이지 하나를 그리고 끝에 "더 보기" 버튼을 두거나, (b) 화면 전체를 `FlatList`(머리글 = 잔액·신청 영역)로 바꿔 `onEndReached`로 붙인다. 무한 스크롤 목표에 맞추려면 (b)다.
- `RewardApply` 후보 목록(`RewardApply.tsx:37`, `223`)은 휴대폰 기록 전부를 그린다. 신청할 수 있는 것을 위로, 나머지는 접고 "N개 더 보기"로 두는 정도면 충분하다.

### 3.4 운영자 화면(admin.tsx) — 서버 커서 + "더 보기"

운영자 몇 명만 쓰는 화면이라 무한 스크롤보다 **잘림이 보이게 하고 이어 읽을 수 있게** 하는 것이 우선이다.

```
GET /admin/rewards/review?limit=50&cursor=<submitted_at,id>         → { items, next_cursor }   // 오래된 순 유지(작업 대기열)
GET /admin/rewards/payouts?state=paid&limit=50&cursor=<...>&order=desc → { items, next_cursor } // 기록성 탭(paid·cancelled·failed)은 최신순
GET /admin/rewards/bonuses?state=released&limit=50&cursor=<decided_at,id> → { items, next_cursor }
```

- 심사: 검사결과를 줄마다 따로 읽지 말고(`RewardAdmin.java:95`) `WHERE submission_id = ANY(?)` 한 번이나 `json_agg` 하위 쿼리로 합친다.
- 받기: 처리 대기 탭(`requested`, `approved`, `sending`)은 오래된 순, 기록성 탭(`paid`, `cancelled`, `failed`)은 최신순으로 정렬을 나눈다. 제목의 "N건"은 별도 `count`나 "50건+" 표시로 바꾼다.
- 앱: `useList`(`admin.tsx:63-69`)를 `{items, nextCursor, loadMore}`로 넓히고, 목록 끝에 "더 보기" 버튼을 둔다. 화면이 폼과 탭이 섞인 `KeyboardSafe>ScrollView`라 `FlatList`로 바꾸는 이득은 작다.
- 하위 호환: 기존 클라이언트가 배열을 기대하므로(`appsvc.ts:407`, `411`, `415`) `cursor`나 `limit`이 오면 새 형식을 주거나, `/v2/...` 경로를 따로 둔다.

### 3.5 유지

랭킹(상위 N + 나), 홈 최근 기록(2~3개), 그날 요리 시트, 달력·배지·미션, 모집 참여(1~3편), 분석 상태(1건), 카드·보기·공유·표지·장면 고르기(한 기록의 단계 수), 설정·계정·로그인 폼, 운영 웹의 오류 묶음(14일·200 상한)과 모집 현황(정원으로 묶임).

## 4. 우선순위 제안

1. **둘러보기 서버 피드 계약(§3.1)**: 다른 사람 영상 전환과 같은 Task에서 정한다. 공개 동의·저장 위치 결정이 먼저다.
2. **포인트 내역 커서 + "이미 낸 기록" 판정 분리(§3.3)**: 지금도 50개를 넘으면 화면이 사실과 다르게 보일 수 있는 결함이다.
3. **운영자 받기 탭 정렬·잘림 표시(§3.4)**: 200건이 넘으면 최근 지급이 보이지 않는다.
4. **내 요리 FlatList 전환(§3.2)**: 서버 변경 없이 클라이언트만 고친다. 기록이 쌓이는 속도에 맞춰 진행한다.

## 5. 한계

- `origin/master` 코드를 읽어 판단했다. 실제 사용자별 기록 수·지급 건수 같은 운영 DB 수치는 보지 않았으므로 "현실적 최대"는 코드상 상한과 사용 방식에서 추정한 값이다.
- 휴대폰에서 목록 길이에 따른 그리기 시간·메모리는 측정하지 않았다.
- `reward.payout`·`reward.bonus` 사용자별 색인 유무는 `db/migration`에서 `CREATE INDEX ... ON reward.(payout|bonus)`를 찾지 못한 것에 근거한다. 다른 형태(예: 표 정의 안 제약)로 있을 수 있으니 구현 전에 확인한다.
