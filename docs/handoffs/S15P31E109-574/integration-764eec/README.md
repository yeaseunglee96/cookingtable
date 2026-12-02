# 통합 검수 앱 합성 UI 회귀

2026-11-12 07:56~08:03 KST에 검수 앱과 639를 합친 `764eec324cc29211de5f905252b022330b559362`의 별도 임시 소스 복사본을 Edge 360×780에서 조작했다. 가짜 HTTP와 독립 브라우저 컨텍스트를 쓴 시험이며 실제 계정·운영 데이터·개인 영상·영상 분석 모델을 사용하지 않았다. 사전계획은 Jira 639 댓글 325367이다.

- `integrated-ui.py`, `results.json`, `delete-B.png`: 컨텍스트 A에서 합성 기록 삭제 버튼을 누르고 가짜 DELETE를 관찰한 뒤, 같은 가짜 서버의 삭제 응답을 받는 별도 컨텍스트 B에서 기록이 제거되고 삭제 목록에 남는 것을 확인했다. 실제 서버의 소유권 검증이나 두 물리 휴대폰 시험이 아니다.
- `integrated-ui.py`, `results.json`, `name-after.png`: 가짜 서버의 첫 기록 PUT 응답을 보류한 상태에서 실제 이름 수정 화면을 사용했다. 응답을 풀자 이전 이름, 새 이름 순으로 PUT이 나갔고 가짜 서버에 마지막 새 이름이 남았다. 첫 화면 자동화에서 중복 라벨 선택 오류가 나와 텍스트 입력 역할을 명시해 재실행했다.
- `draft-test.py`, `evidence/draft-back-replace-after.json`: 합성 초안 수정 뒤 브라우저 뒤로가기·이어하기, 갤러리와 샘플 교체 취소 후 이름 보존 및 명시 교체를 재확인했다. Android 시스템 뒤로가기나 따라 찍기 완료는 이 회차에 시험하지 않았다.

소스는 해당 커밋의 `git archive`로 추출했고 `state.tsx`, `syncqueue.ts`, `deleted.ts`의 Git blob은 각각 `5232ed425937fda0c2553d04bb77b0cbeb19599e`, `43d30f51f8118b03cff643a99553aaa51c10609e`, `40279c0f566d06415e030a124507f10a7ff26d3b`로 원본과 일치했다. 임시 복사본의 Git LFS 포인터 때문에 첫 웹 번들이 실패해 기존 checkout에서 SHA-256 일치가 확인된 앱 자산 26개만 복사한 뒤 재실행했다. node_modules는 기존 설치를 참조했다.

재현 시 임시 경로에 해당 커밋의 앱을 복사하고 의존성과 동일 해시의 LFS 자산을 준비해 `npm run web -- --port 18980 --offline`으로 띄운다. Python Playwright와 Edge가 필요하다. 이 폴더를 임시 폴더에 복사해 두 스크립트를 실행하면 화면 이미지와 JSON을 그 복사본에 기록한다. `integrated-ui.py`는 로컬 API만 가짜 응답하고 외부 주소를 차단한다. `draft-test.py`는 API 요청을 차단한다. 로컬 fixture 영상은 각각 합성 10초(`94c9043f7656ea1234482d3dd5bb415f8108376e5d59e9026a4c0f92dba01b67`)와 31초(`9141eaf51ecf5de56971615552913898e6cef7c8d9cf1529a73406a795ddde91`)다. fixture는 실제 참여자의 영상이 아니다.
