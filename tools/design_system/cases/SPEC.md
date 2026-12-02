# 사례(case) 작성 규격

영상 한 장면에서 "원래 디자인 → 진행자가 고친 디자인"을 **와이어프레임 두 장 + 설명**으로 옮긴다.
원본 화면을 그대로 베끼지 않는다. 바뀐 점이 드러날 만큼만 요소를 추상화해 그린다(로고·실제 브랜드명·사진은 쓰지 않는다).

## 파일

`cases/groupN.json` = 사례 배열. 예시는 `cases/group3.json`의 `1QFnpFbUBOs-a`. 확인: `node tools/preview.cjs cases/groupN.json <출력폴더>` → PNG를 Read로 열어 본다.

## 사례 필드

| 필드 | 뜻 |
|---|---|
| `id` | `<영상ID>-a`, `-b` … |
| `video` | 영상 ID |
| `time` | 고치기 시작한 시점(초, 정수). 링크 `youtu.be/<ID>?t=<time>`에 쓴다 |
| `chapter` | 교과서 장 번호(아래 표) 하나 |
| `screen` | 화면 종류, 짧게 (예: "모바일 상품 상세", "웹 대시보드", "로그인") |
| `title` | 규칙 한 줄, 명령형 25자 안팎 (예: "사이드바를 띄우지 말고 왼쪽 끝에 붙인다") |
| `problem` | 원래 무엇이 문제였나. 1~2문장 |
| `fix` | 어떻게 고쳤나. 수치가 확인되면 넣는다(예: "본문 12→14"). 1~2문장 |
| `why` | 왜 좋아졌나. 1문장 |
| `evidence` | `"화면 확인"`(프레임을 직접 봄) 또는 `"자막만"`(화면에서 확인 못 함) |
| `frame` | `{"kind":"mobile"|"web"|"part","w":..,"h":..,"bg":토큰}`. 모바일 360×720 안팎, 웹 960×600 안팎, 부품 확대는 part로 자유 |
| `before`, `after` | 요소 배열(아래). 같은 frame을 공유한다 |
| `marks` | `[{"n":1,"text":"무엇을 어떻게 바꿨나"}]`. after(가끔 before)의 요소에 `"mark":1`로 같은 번호를 단다 |

## 요소

좌표는 frame 안의 px. 글자의 `y`는 **글자 바닥선**이다.

| `t` | 필드 |
|---|---|
| `box` | x,y,w,h, r, fill, stroke, sw, shadow(true), dash(true), text, size, weight, color, align |
| `button` | box와 같음. 기본 검정 채움·흰 글자·r 8 |
| `input` | box와 같음. 기본 흰 채움·회색 테두리·왼쪽 회색 글자 |
| `chip` | box와 같음. 기본 연회색 알약 |
| `text` | x,y,text(`\n` 줄바꿈), size, weight(400/600/700), color, align(start/middle/end), lh, ls(자간) |
| `line` | x1,y1,x2,y2, color, sw, dash |
| `img` | x,y,w,h,r, text(작은 캡션) — 사진·썸네일 자리 |
| `icon` | x,y,s(크기),name,color,filled — name: search menu back chevron down close heart cart bell user plus check star home share more filter calendar chat send image play info lock grid location setting |
| `circle` | cx,cy,r, fill, stroke |
| `bars` | x,y,w,lines,gap,h,color — 본문 자리 회색 막대(중요하지 않은 글) |

공통: `mark`(번호), `opacity`.

색 토큰: `ink #1f1f1f`, `text2 #505050`, `muted #767676`, `faint #c9ccc6`, `surface #f2f2f0`, `line #e1e3dd`, `white`, `dark #2a2b29`, `brand #3157d5`, `brandSoft #e8eefc`, `danger`, `ok`. 문제의 핵심이 특정 색일 때만 `#rrggbb`를 직접 쓴다(예: 형광 그라디언트를 흉내 낸 진한 보라). `mark` 주황은 표시 번호 전용이라 요소 색으로 쓰지 않는다.

## 잘 그리는 법

- 고친 점이 **한눈에 보이게** 과장 없이 그린다. 글자 크기·굵기·여백을 바꿨다면 숫자로 실제 차이를 낸다.
- 바뀌지 않은 부분은 `bars`·`img`로 단순하게. 바뀐 부분은 실제 한국어 글자로(일반적인 문구: "상품명", "29,000원", "로그인").
- 표시 번호는 2~4개. 번호 없는 사소한 차이는 넣지 않는다.
- 전·후 와이어프레임이 같은 frame 크기를 쓴다.

## 교과서 장 번호

1 핵심 원칙 · 4 타이포 · 5 색·대비 · 6 여백·정렬·레이아웃 · 7 위계·그룹핑·카드·선 · 8 효과 · 9 컴포넌트 · 10 아이콘·이미지 · 11 문구 · 12 흐름·상태·케이스 · 13 화면 유형별 · 14 반응형 · 17 AI 생성 디자인 결함
