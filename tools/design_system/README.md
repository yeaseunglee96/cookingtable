# UI 판단 기준 — 디자인 시스템 페이지

주소: https://k15e109.p.ssafy.io/design/ (관리자 대시보드와 같은 Nginx 비밀번호)

유튜브 「디자이너 마디」 영상에서 뽑은 교과서(`textbook.md`, 원본은 작업 폴더의 `rules/ui-design-textbook.md`)와,
진행자가 고친 장면을 전·후 와이어프레임으로 다시 그린 사례(`cases/group*.json`)를 한 페이지로 보여 준다.
와이어프레임은 화면에 들어오면 고치기 전 → 고친 뒤로 움직이며 바뀐다(같은 요소끼리 짝지어 위치·크기·색이 이동).

## 보고서·발표의 목적에 맞춰 참고할 기준

[처음 보는 사람이 이해할 수 있는 보고서·발표](../../docs/reader-first-content-standard.md)에 2026-11-08~09 사용자 피드백과 표현·화면 구성의 전후 예시를 정리했다. 먼저 문서별 적용 범위와 필수 정보 보존 기준을 읽고, 모델의 역할·숫자의 의미 등 해당 자료에 맞는 예시만 참고한다. 출처·정의·한계를 본문에서 일괄 제외하거나 공통 자산을 일괄 변경하지 않는다. 큰 화면·영상·실제 시연 구성은 당시 쿠킹테이블 발표에 한정한다. 사용자 피드백은 교과서 영상의 인용과 구분한다.

## 파일

| 파일 | 역할 |
|---|---|
| `index.html`, `app.css`, `app.js` | 페이지. 서버 CSP가 `script-src 'self'`라 인라인 스크립트 없음 |
| `wire.js` | 사례 JSON → SVG. `render`(한 상태), `morph`(전·후 한 SVG), `setState` |
| `data.js` | `tools/build.cjs`가 만든 묶음(교과서 장 + 사례). 직접 고치지 않는다 |
| `cases/SPEC.md` | 사례 작성 규격 |
| `tools/preview.cjs` | 사례마다 전·후 PNG를 찍어 확인 |
| `deploy.sh` | 서버에 올리기 |
| `kits/blogdeck/` | 기술 블로그형 목록·슬라이드 발표 키트. 예시는 `kits/blogdeck/example/`, 쓰는 법은 그 폴더의 README |

## 고치고 올리기

```sh
node tools/build.cjs                      # 교과서·사례 → data.js
python -m http.server 8790                # http://127.0.0.1:8790/ 로 확인 (?state=a 는 모두 고친 뒤 상태)
K15_KEY=<서버 키> bash deploy.sh
```

영상 파일은 사례를 만든 뒤 지웠다. 저장소·서버에는 영상·화면 캡처가 없고, 와이어프레임은 바뀐 점만 남겨 새로 그린 그림이다.
