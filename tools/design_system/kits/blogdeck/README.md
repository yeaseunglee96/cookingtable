# blogdeck — 기술 블로그형 목록 + 슬라이드 발표 키트

미색 지면, 모노 소제목, 왼쪽 TREE 목차와 진행 막대, 픽셀 아이콘을 쓰는 발표 키트다.
첫 화면은 주제 목록이고, 주제를 누르면 슬라이드로 넘겨 본다.

## 쓰는 법

1. `example/` 폴더를 복사해 시작한다. 키트 파일(`blogdeck.css`·`blogdeck.js`·`fonts/`)은 예시처럼 상대 경로로 읽거나, 폴더째 복사한다.
2. `index.html`에서 `blogdeck.css`, `blogdeck.js`, 그다음 내 `content.js`를 읽는다.
3. `content.js`에서 `BD.start({ title, brand, intro, meta, topics: [...] })`를 부른다.
   - 주제: `{ group, tag, icon, title, short, lede, meta: [[이름, 값]...], slides: [{ h, html }] }`
   - 화면 정리: `hide: ["keys", "nav", "next", "foot", "meta", "note"]`처럼 넣으면 키 안내·위쪽 메뉴·다음 주제·아래 막대·표지 정보 줄·작은 설명과 출처를 숨긴다. 회사 발표처럼 청중용 화면에서 쓴다. 키보드 넘기기는 그대로 된다.
   - 첫 그룹의 첫 주제가 목록 맨 위 큰 칸(핵심)으로 나온다. 표지 슬라이드는 자동으로 붙는다.
   - 조각 함수: `BD.bars`, `BD.stats`, `BD.flow`, `BD.loop`(피드백 루프, 상자 5개 기준), `BD.list`, `BD.icon`
   - 아이콘: logo, chart, phone, layers, pipe, flask, camera, live, bulb (`blogdeck.js`의 ICONS에 10×10 격자로 추가)
4. 인라인 스크립트가 없어 `script-src 'self'` 서버에도 올릴 수 있다.

처음 쓰인 곳: 2026-11-05 회사 미팅 업무 보고(S15P31E109-462). 그 발표 본문과 수치는 저장소에 올리지 않았다.

## 키

→ Space PageDown 다음 · ← PageUp 이전 (주제 끝·표지에서는 목록으로 나가고, 목록에서 →는 다음 주제로 들어감. 목록에 다음 주제가 표시됨) · Esc/H 목록 · 1~9 주제 · F 전체 화면 · D 어두운 화면

## 디자인 기준

- 포인트 색(`--accent`)은 타일·핵심 수치·강조 막대에만 쓴다.
- 소제목·날짜·번호는 모노, 본문은 Pretendard.
- 카드로 감싸지 않고 선과 여백으로 나눈다.
