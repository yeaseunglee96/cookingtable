// Builds research/decisions/20261020_S2_프레임선별_전략.docx in report template A (S15P31E109-95).
// The figure comes from runs/20261020_v1/cost_recall.png, which run.py regenerates (PNG is git-ignored under experiments/).
const fs = require('fs');
const path = require('path');
const {
  Document, Packer, Paragraph, TextRun, HeadingLevel, AlignmentType, Table, TableRow, TableCell,
  WidthType, ShadingType, BorderStyle, ImageRun, PageBreak, Footer, Header, PageNumber,
  TableOfContents, LevelFormat,
} = require('docx');

const ROOT = path.resolve(__dirname, '../../../..');
const RUN = path.resolve(__dirname, '../runs/20261020_v1');
const OUT = path.join(ROOT, 'research/decisions/20261020_S2_프레임선별_전략.docx');

// --- template A tokens and helpers (docs/templates/benchmark_report/A_default/build_template.js) ---
const FONT = 'Malgun Gothic';
const MONO = 'Consolas';
const PRIMARY = '08715B';
const INK = '242B2F';
const MUTED = '6B767C';
const LINE = 'D9E1E4';
const FILL = 'EEF4F1';
const W = 9026;

const t = (text, o = {}) => new TextRun({ text, font: o.mono ? MONO : FONT, ...o });
const p = (children, o = {}) => new Paragraph({ children: [].concat(children), ...o });
const h1 = (text) => new Paragraph({ heading: HeadingLevel.HEADING_1, keepNext: true, children: [t(text)] });
const h2 = (text) => new Paragraph({ heading: HeadingLevel.HEADING_2, keepNext: true, children: [t(text)] });
const bullet = (children) => new Paragraph({ numbering: { reference: 'bullets', level: 0 }, children: [].concat(children) });
let listInstance = 0;
// each numbered list restarts at 1: call restart() before the first item of a new list
const restart = () => { listInstance += 1; return []; };
const numbered = (children) => new Paragraph({ numbering: { reference: 'steps', level: 0, instance: listInstance }, children: [].concat(children) });
const caption = (text) => new Paragraph({ style: 'Caption', keepNext: true, children: [t(text)] });
const note = (text) => new Paragraph({ style: 'Guide', children: [t(text)] });
// **bold** spans inside a string
const rich = (s, o = {}) => s.split(/(\*\*[^*]+\*\*)/).filter(Boolean).map((part) =>
  part.startsWith('**') ? t(part.slice(2, -2), { bold: true, ...o }) : t(part, o));

const border = { style: BorderStyle.SINGLE, size: 4, color: LINE };
const borders = { top: border, bottom: border, left: border, right: border };
function table(headers, rows, widths, opts = {}) {
  const right = new Set(opts.right || []);
  const hot = new Set(opts.hot || []);
  const cell = (content, head, w, i, ri) => new TableCell({
    width: { size: w, type: WidthType.DXA }, borders,
    shading: head ? { type: ShadingType.CLEAR, fill: FILL, color: 'auto' } : (hot.has(ri) ? { type: ShadingType.CLEAR, fill: 'F4FAF7', color: 'auto' } : undefined),
    margins: { top: 60, bottom: 60, left: 100, right: 100 },
    children: [p(t(content, { bold: head || hot.has(ri), size: 18 }), { alignment: !head && right.has(i) ? AlignmentType.RIGHT : AlignmentType.LEFT })],
  });
  return new Table({
    width: { size: W, type: WidthType.DXA }, columnWidths: widths,
    rows: [
      new TableRow({ tableHeader: true, children: headers.map((h, i) => cell(h, true, widths[i], i, -1)) }),
      ...rows.map((r, ri) => new TableRow({ children: r.map((c, i) => cell(c, false, widths[i], i, ri)) })),
    ],
  });
}
function box(lines) {
  return new Table({
    width: { size: W, type: WidthType.DXA }, columnWidths: [W],
    rows: [new TableRow({ children: [new TableCell({
      width: { size: W, type: WidthType.DXA },
      borders: { top: border, bottom: border, right: border, left: { style: BorderStyle.SINGLE, size: 24, color: PRIMARY } },
      shading: { type: ShadingType.CLEAR, fill: FILL, color: 'auto' },
      margins: { top: 120, bottom: 120, left: 200, right: 200 },
      children: lines,
    })] })],
  });
}
const gap = () => p('', { spacing: { after: 60 } });

// --- content (mirrors research/decisions/20261020_S2_프레임선별_전략.md) ---
const cover = [
  p(t('ROBOTABLE · S15P31E109', { color: PRIMARY, bold: true, size: 20 }), { spacing: { before: 2400 } }),
  p(t('S2 프레임 선별 전략 제안', { bold: true, size: 44, color: INK }), { spacing: { before: 200, after: 120 } }),
  p(t('벤치마크 · 방법론 보고서', { size: 24, color: MUTED }), { spacing: { after: 600 } }),
  table(['항목', '내용'], [
    ['문서 종류', '방법론 정리 (전략 제안)'],
    ['Jira 키', 'S15P31E109-95 (제안서) · 근거 실험 S15P31E109-94 · Story S15P31E109-93'],
    ['작성자', '이예승'],
    ['작성일 / 버전', '2026-10-20 / v1.0'],
    ['상태', '제안 (팀 결정 전)'],
    ['참조 라벨 성격', '개인 사람 검수 라벨을 정답으로 가정 (개발 노출 32편, 독립 최종 평가 아님)'],
    ['실험 폴더', 'experiments/frame_sampling/20261020_S15P31E109-94_s2_oracle_budget/'],
  ], [2400, W - 2400]),
  p(new PageBreak()),
  new TableOfContents('목차', { hyperlink: true, headingStyleRange: '1-2' }),
  p(new PageBreak()),
];

const body = [
  h1('1. 요약'),
  box([
    p(rich('**권고: 적응형 이분 탐색 + S1 안전망.** 8초 간격으로 1차 판독하고 S1 후보 ±2초를 1초 간격으로 함께 판독한다. 이웃한 두 판독의 상태가 다르면 1초 간격이 될 때까지 반씩 쪼갠다. S4는 혼자 튀는 판독을 무시하고 판독 간격을 불확실성 폭으로 쓴다.')),
  ]),
  gap(),
  bullet(rich('**근거 (오라클 S3 상한):** 분당 23.1프레임으로 경계 재현율 ±5초 98.8%, 평균 오차 0.27초. 균일 1fps(분당 60.1프레임, 99.8%)의 38% 비용.')),
  bullet(rich('**명세서를 문자 그대로 읽은 방식("S1 후보 주변만 조밀")은 권하지 않는다.** 사람 경계의 30%가 S1 후보에서 5초 넘게 떨어져 있어 95.0%에 그치며, 같은 비용의 균일 0.5fps(96.7%)보다 낮다.')),
  bullet(rich('**전제 조건:** S3가 고정 어휘로 상태를 판독해야 한다. 자유 서술 라벨이면 같은 상태도 다르게 적혀 이분 탐색이 폭주한다.')),
  bullet(rich('**한계:** 완벽한 S3를 가정한 상한이다. 실제 VLM의 판독 오류율과 오류 군집은 아직 측정하지 않았다.')),

  h1('2. 목적과 연구 질문'),
  p(t('명세서는 S2를 "판독할 프레임 선별 — 후보 지점 주변은 조밀하게, 그 외는 성기게"로 정의하고, 측정 항목을 재현율·경계 평균 오차·판독 프레임 수(비용)로 둔다. 이 제안서가 답하려는 질문은 두 가지다.')),
  ...restart(),
  numbered(t('S1 후보가 주어졌을 때 어떤 프레임을 고르면 가장 적은 판독으로 사람 경계를 복원하는가?')),
  numbered(t('VLM이 프레임을 잘못 읽으면 각 전략은 얼마나 무너지는가?')),
  p(t('S1 담당 팀원의 판단("수치보다 분할 지점의 성향을 보고 S2로 넘어가자")에 따라, S1 성능을 더 올리기 전에 S2가 S1의 성향(놓치는 위치, 후보 밀도)에 어떻게 대응해야 하는지를 먼저 본다.')),

  h1('3. 데이터와 실험 설정'),
  h2('3.1 입력과 가정'),
  caption('표 1. 실험 설정'),
  table(['항목', '값'], [
    ['정답', 'Dataset/manifest.csv 개인 검수 라벨 32편, 451구간, 419경계, 148분'],
    ['S1 후보', 'S15P31E109-90 W35 boundary_f1 교차검증 예측, 분당 2.77개 (각 영상은 자기를 뺀 fold에서 고른 설정)'],
    ['S3', '오라클: 판독 프레임에 그 시각의 사람 구간을 상태로 붙임. 보조로 라벨 문구만 보는 판독기, 판독 오류 5/10/20%'],
    ['S4', '이웃 판독의 상태가 다르면 두 프레임 가운데에 경계, 간격을 불확실성 폭으로. 선택적으로 이웃 평활화'],
    ['프레임당 토큰', '1,980 (저장소 Gemini 호출 영수증 5,730건 중앙값, gemini-3.8-flash medium)'],
    ['모델·유료 호출', '0회'],
  ], [2200, W - 2200]),
  h2('3.2 S2 설계에 영향을 주는 데이터 사실'),
  caption('표 2. 데이터 사실'),
  table(['사실', '수치', 'S2에 주는 의미'], [
    ['사람 구간 길이', '중앙값 10.7초, 4초 미만 97개(22%), 2초 미만 36개', '바닥 간격이 8초를 넘으면 짧은 구간이 통째 빠진다'],
    ['S1 후보와 사람 경계 거리', '5초 안 70.2%, 10초 안 80.0%, 20초 안 88.3%', '경계의 30%는 S1 후보 근처에 없다'],
    ['경계 밀도', '사람 분당 2.83개, S1 분당 2.77개', '후보 수는 충분하지만 위치가 어긋난다'],
    ['같은 라벨이 이어지는 경계', '6개', '라벨만 보는 판독기로는 찾을 수 없다'],
  ], [2300, 3300, W - 5600]),

  h1('4. 비교 방법'),
  caption('표 3. 비교한 S2 전략'),
  table(['계열', '내용'], [
    ['균일', '0.125~2fps 등간격'],
    ['명세서식 (S1 주변 조밀)', '바닥 간격 8/16/32초 + S1 후보마다 ±2~6초를 0.5~1초 간격'],
    ['적응형', '바닥 간격 2~16초 판독 → 이웃 상태가 다른 구간만 1초까지 이분'],
    ['적응형 + S1', '적응형 + 1차 판독에 S1 후보 ±2초를 1초 간격으로 추가'],
    ['S1 밀도 바닥 간격', 'S1 후보가 30초 창에 2개 이상이면 4초, 아니면 16초 바닥 간격 + S1 ±2초 + 이분'],
    ['예산 고정 적응형', '적응형 + S1(바닥 8초)을 분당 프레임 예산 안에서 넓은 불일치 구간부터 이분'],
  ], [2600, W - 2600]),

  h1('5. 평가 지표'),
  caption('표 4. 평가 지표'),
  table(['지표', '정의', '좋은 방향'], [
    ['분당 판독 프레임', 'S3가 읽는 프레임 수 ÷ 영상 분 (비용)', '낮을수록'],
    ['경계 재현율 ±1/±5초', '사람 경계 중 예측 경계와 일대일로 맞은 비율', '높을수록'],
    ['정밀도 ±5초', '예측 경계 중 맞은 비율 (판독 오류가 있을 때 의미)', '높을수록'],
    ['평균 오차', '맞은 경계의 시각 차이 평균', '낮을수록'],
  ], [2400, 5100, W - 7500]),

  h1('6. 결과'),
  h2('6.1 오라클 S3에서의 비용과 정확도'),
  caption('표 5. 전략별 결과 (오라클 S3)'),
  table(['전략', '분당 프레임', '재현율 ±5초', '재현율 ±1초', '평균 오차'], [
    ['균일 1fps', '60.1', '99.8%', '99.8%', '0.33초'],
    ['균일 0.5fps', '30.1', '96.7%', '96.7%', '0.56초'],
    ['명세서식 바닥 8초, ±4초 1초 간격', '29.5', '95.0%', '76.8%', '0.77초'],
    ['명세서식 바닥 16초, ±4초 1초 간격', '26.3', '85.9%', '73.8%', '0.69초'],
    ['적응형 바닥 8초', '15.0', '97.4%', '97.4%', '0.33초'],
    ['적응형 + S1 바닥 8초 (권고)', '23.1', '98.8%', '98.8%', '0.27초'],
    ['S1 밀도 바닥 간격 4/16초', '23.0', '97.9%', '97.9%', '0.27초'],
    ['예산 고정 적응형 분당 30', '22.9', '98.6%', '98.1%', '0.29초'],
  ], [3426, 1300, 1450, 1450, 1400], { right: [1, 2, 3, 4], hot: [5] }),
  gap(),
  p(new ImageRun({ type: 'png', data: fs.readFileSync(path.join(RUN, 'cost_recall.png')), transformation: { width: 600, height: 343 } }), { alignment: AlignmentType.CENTER, keepNext: true }),
  caption('그림 1. 판독 프레임 수(분당, 로그 축) 대비 경계 재현율 ±5초. 적응형 계열이 균일 곡선의 왼쪽 위, 명세서식이 오른쪽 아래에 있다.'),
  h2('6.2 판독 오류가 있을 때'),
  caption('표 6. 판독 오류율 10% (seed 3개 평균)'),
  table(['전략', '분당 프레임', '재현율 ±5초', '정밀도', '정밀도 (평활화)'], [
    ['균일 1fps', '60.0', '99.9%', '20%', '56%'],
    ['균일 0.5fps', '30.1', '97.9%', '34%', '68%'],
    ['명세서식 바닥 8초', '29.5', '96.2%', '35%', '69%'],
    ['적응형 + S1 바닥 8초', '27.8', '99.4%', '37%', '65%'],
  ], [3426, 1300, 1450, 1300, 1550], { right: [1, 2, 3, 4], hot: [3] }),

  h1('7. 해석과 한계'),
  h2('7.1 해석'),
  bullet(t('명세서식은 S1이 놓친 30%를 바닥 간격으로만 되찾을 수 있어, 같은 비용의 균일 샘플링보다 낫지 않다. S1 성능이 크게 오르기 전까지 판독 위치를 S1에 전적으로 맡기면 안 된다.')),
  bullet(t('적응형은 "이웃 판독이 다르다"는 사실 자체를 경계 신호로 써서 S1이 놓친 경계도 찾는다. S1은 판독 위치를 정하는 주인이 아니라 바닥 간격 사이에 숨은 짧은 구간을 잡는 안전망이다(바닥 16초에서 S1을 더하면 93.1%→97.6%).')),
  bullet(t('판독 오류는 모든 전략의 정밀도를 크게 떨어뜨린다. 이는 S2가 아니라 S3·S4의 문제이며 이웃 평활화만으로 정밀도가 약 2배 오른다. 평활화 후 정밀도는 전략 간 차이가 작다(65~69%). 적응형의 이점은 같은 비용에서의 재현율과 오차다.')),
  bullet(t('예산 고정 적응형은 바닥 간격과 S1 구간만으로 분당 약 20프레임을 써서, 그보다 작은 예산은 실제로 걸리지 않았다.')),
  h2('7.2 권고 S2 설계 (제안)'),
  ...restart(),
  numbered(t('1차 판독: 0초부터 8초 간격 + 각 S1 후보 ±2초를 1초 간격.')),
  numbered(t('2차 이후: 이웃한 두 판독의 상태가 다르면 가운데 프레임을 판독한다. 간격이 1초 이하가 될 때까지 반복한다(3라운드). 각 라운드의 프레임은 한 번에 묶어 S3에 보낸다.')),
  numbered(t('S4: 앞뒤가 같은데 가운데 하나만 다른 판독은 무시한다. 남은 상태 변화마다 두 판독의 가운데를 경계로, 간격을 불확실성 폭으로 둔다.')),
  numbered(t('예상 비용: 10분 영상 230~280프레임, 약 46만~55만 토큰(프레임당 1,980토큰). 1fps(600프레임, 약 119만 토큰)의 38~47%.')),
  h2('7.3 S3에 대한 전제 조건'),
  bullet(rich('**고정 어휘:** 상태 비교가 의미 있으려면 S3가 회사 제공 판독 어휘 중 하나로 답해야 한다. 현재 AI 초안이 사람보다 구간을 5.8배 잘게 나누는 것도 자유 서술 라벨 때문으로 보인다.')),
  bullet(rich('**순차 호출:** 이분 탐색은 앞 라운드 결과로 다음 프레임을 정하므로 S3 호출이 3~4라운드로 나뉜다.')),
  h2('7.4 한계'),
  bullet(t('완벽한 S3를 가정한 상한이다. 실제 VLM은 비슷한 장면을 연달아 틀리는 식으로 오류가 몰리며, 무작위 오류 모델보다 불리할 수 있다.')),
  bullet(t('S1 후보는 S15P31E109-90 W35다. 팀원의 egemma·PELT 후보로 다시 실행해야 한다.')),
  bullet(t('32편은 개발 노출 자료이며 독립 최종 평가가 아니다.')),
  h2('7.5 다음 단계'),
  ...restart(),
  numbered(t('팀원 S1 결과(egemma·PELT)가 공유되면 같은 실험을 다시 실행한다.')),
  numbered(t('고정 어휘로 몇 편을 Gemini(gemini-3.8-flash, medium)로 판독해 실제 판독 오류율과 오류 군집을 측정한다. 유료 호출이라 범위와 예상 토큰을 정해 승인받는다.')),
  numbered(t('위 결과로 권고 설계를 확정할지 팀이 결정한다.')),

  h1('8. 재현 정보'),
  caption('표 7. 재현 정보'),
  table(['항목', '값'], [
    ['코드', 'experiments/frame_sampling/20261020_S15P31E109-94_s2_oracle_budget/run.py (MR !61, SHA 903807126a8e28218c04e390e7966fa9aa79a2ea)'],
    ['실행 명령', 'python experiments/frame_sampling/20261020_S15P31E109-94_s2_oracle_budget/run.py --run-id 20261020_v1'],
    ['설정 파일', '같은 폴더 config.yaml'],
    ['결과 위치', 'runs/20261020_v1/ (results.csv, per_video.csv, stats.json, cost_recall.svg)'],
    ['입력·라벨 해시', 'runs/20261020_v1/protocol.json'],
    ['비용', '모델·유료 호출 0회'],
  ], [2200, W - 2200]),
  note('이 Word 판은 research/decisions/20261020_S2_프레임선별_전략.md와 같은 내용이며, report/build_decision_docx.js로 다시 만든다.'),
];

const doc = new Document({
  creator: 'Robotable team', title: 'S2 프레임 선별 전략 제안',
  styles: {
    default: { document: { run: { font: FONT, size: 20, color: INK }, paragraph: { spacing: { line: 312, after: 100 } } } },
    paragraphStyles: [
      { id: 'Heading1', name: 'Heading 1', basedOn: 'Normal', next: 'Normal', quickFormat: true,
        run: { font: FONT, size: 32, bold: true, color: PRIMARY }, paragraph: { spacing: { before: 360, after: 160 }, outlineLevel: 0,
        border: { bottom: { style: BorderStyle.SINGLE, size: 6, color: LINE, space: 4 } } } },
      { id: 'Heading2', name: 'Heading 2', basedOn: 'Normal', next: 'Normal', quickFormat: true,
        run: { font: FONT, size: 26, bold: true, color: INK }, paragraph: { spacing: { before: 240, after: 120 }, outlineLevel: 1 } },
      { id: 'Caption', name: 'Caption', basedOn: 'Normal', next: 'Normal', quickFormat: true,
        run: { font: FONT, size: 18, bold: true, color: INK }, paragraph: { spacing: { before: 120, after: 120 }, alignment: AlignmentType.CENTER } },
      { id: 'Guide', name: 'Guide', basedOn: 'Normal', next: 'Normal', quickFormat: true,
        run: { font: FONT, size: 18, italics: true, color: MUTED }, paragraph: { spacing: { after: 120 } } },
    ],
  },
  numbering: { config: [
    { reference: 'bullets', levels: [{ level: 0, format: LevelFormat.BULLET, text: '•', alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 400, hanging: 260 } } } }] },
    { reference: 'steps', levels: [{ level: 0, format: LevelFormat.DECIMAL, text: '%1.', alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 400, hanging: 300 } } } }] },
  ] },
  features: { updateFields: true },
  sections: [{
    properties: { page: { margin: { top: 1440, bottom: 1440, left: 1440, right: 1440 } } },
    headers: { default: new Header({ children: [p(t('로보터블 · S2 프레임 선별 전략 제안', { size: 16, color: MUTED }), { alignment: AlignmentType.RIGHT })] }) },
    footers: { default: new Footer({ children: [p(new TextRun({ children: [PageNumber.CURRENT], font: FONT, size: 16, color: MUTED }), { alignment: AlignmentType.CENTER })] }) },
    children: [...cover, ...body],
  }],
});

Packer.toBuffer(doc).then((buf) => { fs.writeFileSync(OUT, buf); console.log(OUT); });
