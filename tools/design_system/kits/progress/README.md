# progress — 진행·단계 표시 키트

얼마나 왔는지, 지금 어느 단계인지를 숫자와 함께 보여 주는 조각 16가지다. 예시: `example/` (서버 주소 https://k15e109.p.ssafy.io/design/kits/progress/example/).

QuixStudio 무료 컴포넌트 「Progress & Steppers」(https://www.quixstudio.net/free/components#progress)의 종류 구성을 참고해
이 디자인 시스템의 색·글꼴로 처음부터 다시 만들었다. 원본의 코드·파일은 들어 있지 않다(원본 이용 조건은 상업적 사용은 허용하나 파일 재배포를 금지).

## 쓰는 법

1. `progress.css`를 읽고 `example/`의 「마크업 보기」를 복사한다. 값은 `style="--v:.47"`(0~1). 스크립트 없이 그려진다.
2. 값을 바꾸거나 숫자를 따라 올리려면 `progress.js`를 읽는다. `PK.set(el, 0.47)`, `PK.count(el, 1417)`, 새로 그린 부분은 `PK.init(root)`.
3. 색은 `--pk-fill`(채움), `--pk-fill-2`(완료), `--pk-hot`(주목·목표선), `--pk-track`(빈 칸), `--pk-ink`, `--pk-muted`, `--pk-surface`. 쓰는 화면의 토큰으로 덮어쓴다.
   어두운 화면은 `.pk-dark` 또는 `[data-theme="dark"]` 안. 여러 조각을 한 곳에 둘 때는 감싸는 요소에 `.pk-scope`를 달아 변수를 한 번만 둔다.
4. 인라인 스크립트가 없어 `script-src 'self'` 서버에 올릴 수 있다. 인라인 `style`(값 --v)은 `style-src 'unsafe-inline'`이 필요하다(우리 서버는 허용).

## 조각

| 묶음 | 클래스 | 언제 |
|---|---|---|
| 막대 | `.pk-bar > i` | 한 가지 비율 |
| | `.pk-segs > i×N` | N 덩어리 중 몇 개 |
| | `.pk-segs` + `.pk-segs-labels` | 정해진 단계를 차례로 |
| | `.pk-scale` + `.pk-ticks` | 0~100 기준선 |
| | `.pk-goal[style=--goal]` | 목표선을 넘었는지 |
| | `.pk-stack > i[style=--v]×3` | 한 정원 안의 여러 몫 + `.pk-legend` |
| | `.pk-bar.is-running` / `.is-unknown` | 진행 중(끝을 앎) / 기다리는 중(모름) |
| 원형 | `.pk-ringbox > svg.pk-ring` | 한 비율을 크게. 원 두 개에 `pathLength="100"` |
| | `svg.pk-ring.is-segmented` + `--n` | 칸 수가 정해진 비율 |
| | `.pk-gauge` | 범위 안의 위치(반원) |
| | `.pk-ringlist` | 여러 항목 비율을 나란히 |
| 단계 | `.pk-timeline > li.is-done/.is-now` | 단계마다 시각·설명 |
| | `.pk-steps` | 한 줄 흐름에서 지금 위치 |
| | `.pk-circles` | 짧은 절차(번호 원) |
| | `.pk-dots` | 쪽 넘김 |
| | `.pk-count[data-pk-count]` | 큰 숫자 따라 올리기 |

## 지킬 것

- 막대에는 `role="progressbar"`와 `aria-label`. 숫자를 글자로도 함께 적고 색만으로 상태를 전하지 않는다.
- 움직임 줄이기 설정(`prefers-reduced-motion`)이면 전환·줄무늬·오가는 막대를 멈춘다.
- 실제 진행률이 없는 그림(설명용)에는 쓰지 않는다. 값은 측정한 숫자에서만 온다.

처음 만든 날: 2026-11-16 (S15P31E109-832).
