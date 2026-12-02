// Builds research/decisions/20261021_S2_확인판독_실험결과.docx in report template A (S15P31E109-124).
// SUPERSEDED (2026-10-22, S15P31E109-153): the Word file is now built from the Markdown with the shared converter in
// design E: node tools/reports/md_report/build.js research/decisions/20261021_S2_확인판독_실험결과.md
// This builder (template A) is kept for the history of the 10-21 and 10-22 morning versions and is not updated.
// The figure comes from runs/20261021_v1/confirm_noise.png, which run.py regenerates (PNG is git-ignored under experiments/).
const fs = require('fs');
const path = require('path');
const {
  Document, Packer, Paragraph, TextRun, HeadingLevel, AlignmentType, Table, TableRow, TableCell,
  WidthType, ShadingType, BorderStyle, ImageRun, PageBreak, Footer, Header, PageNumber,
  TableOfContents, LevelFormat,
} = require('docx');

const ROOT = path.resolve(__dirname, '../../../..');
const RUN = path.resolve(__dirname, '../runs/20261021_v1');
const OUT = path.join(ROOT, 'research/decisions/20261021_S2_확인판독_실험결과.docx');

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

// --- content (mirrors research/decisions/20261021_S2_확인판독_실험결과.md, report rules v2) ---
const cover = [
  p(t('ROBOTABLE · S15P31E109', { color: PRIMARY, bold: true, size: 20 }), { spacing: { before: 0 } }),
  p(t('S2 이분 탐색에서 혼자 튀는 판독을 한 장 더 읽어 확인하면 나아지는가', { bold: true, size: 34, color: INK }), { spacing: { before: 120, after: 80 } }),
  p(t('S2 확인 판독 실험 결과 · 공통 규칙 v2 양식', { size: 22, color: MUTED }), { spacing: { after: 240 } }),
  table(['항목', '내용'], [
    ['작성 · 상태', '이예승 · 2026-10-21 (v2 양식 2026-10-22) · 제안(팀 결정 전) → 실제 판독 파일럿 후 보류 제안(S15P31E109-135)'],
    ['Jira', '실험 S15P31E109-124 · 문서 정리 S15P31E109-127 · 대표 Story S15P31E109-93 · Epic S2'],
    ['질문', '앞뒤와 모두 다른 판독을 1초 옆 프레임으로 확인한 뒤 쪼개면, 판독 오류가 있을 때 프레임 수와 정밀도가 나아지는가'],
    ['대상', 'Dataset 32편 · 경계 419개 · 148분'],
    ['정답 성격', 'B 개인 사람 검수'],
    ['정답 밀도', '분당 2.83개 (32편 평균)'],
    ['평가 층', '판독 결과 (오라클 S3에 인위적 판독 오류를 넣은 시뮬레이션)'],
    ['매칭 · 허용 오차', '일대일 매칭 · ±1·2·5초 (표는 ±5초)'],
    ['예산', '고정 예산 없음. 확인 프레임 포함 분당 판독 프레임. 기존 권고 23.08장/분'],
    ['기준선 · 상한', '기준선 균일 1fps(60.05장/분) · 상한 오라클(오류 0%)'],
    ['비교 기준', '기존 S2 권고: 적응형 이분 탐색 + S1 안전망 (S15P31E109-95)'],
    ['개발 · 평가 분할', '없음 (개발 노출 자료)'],
    ['모델 · 비용', '모델 호출 0회 · 토큰 해당 없음'],
    ['코드 · 자료', '실행 코드 커밋 8c51d110 (실행은 커밋 직전 작업본, protocol.json 기록) · 평가 코드 S15P31E109-94 run.py match·load (903807126a8e) · 결과 커밋 8c51d110 (병합 f2e0c0e0)'],
  ], [2200, W - 2200]),
  p(new PageBreak()),
  new TableOfContents('목차', { hyperlink: true, headingStyleRange: '1-2' }),
  p(new PageBreak()),
];

const body = [
  h1('요약'),
  box([
    p(rich('**쉽게 말하면:** S2는 사진을 성기게 보다가 앞뒤 사진의 단계가 다르면 그 사이를 다시 봅니다. AI가 사진 한 장만 잘못 읽어도 그쪽을 계속 파고들어 사진을 낭비하고 가짜 경계를 냅니다. 그래서 "혼자 튀는 판독은 1초 옆 사진을 한 장 더 보고 믿자"는 규칙을 시험했고, 무작위로 틀리는 경우에는 사진도 아끼고 정확도도 올랐습니다.')),
  ]),
  gap(),
  bullet(rich('**무작위 판독 오류 10%에서 프레임 7.6% 절감, 정밀도 6.1%p 상승.** 분당 27.79→25.68장, 평활화 후 정밀도 ±5초 64.8→70.9% (seed 3개 평균).')),
  bullet(rich('**오류가 없을 때 손실은 경계 1개.** 재현율 ±5초 98.8→98.6%. 1초짜리 실제 구간을 오판독으로 지운 경우다.')),
  bullet(rich('**비슷한 장면을 연달아 틀리는 오류에는 효과가 거의 없다.** 3초 몰린 오류 10%에서 정밀도 56.7→60.1%, 프레임 절감 없음. 실제 Gemini 오류가 이 유형에 가깝다.')),
  bullet(rich('**기존 권고와 공통으로 놓치는 경계 5개는 영상 끝에 있었다.** 마지막 8초 판독 뒤의 짧은 마지막 구간을 아예 읽지 않는다.')),
  bullet(rich('**제안 (팀 결정 전):** 기존 권고에 1초 확인 판독을 더하고, 영상 마지막 프레임도 1차 판독에 넣는다.')),
  bullet(rich('**후속 결과 (2026-10-22):** 실제 Gemini 2편 파일럿(S15P31E109-135)에서는 확인 판독이 진짜 짧은 단계를 지워(구간화) 재현율이 77.3%→68.2%로 떨어졌다. 위 제안은 **보류**로 바꾼다.')),

  h1('1. 질문과 범위'),
  p(t('S2 전략 제안(S15P31E109-95)의 권고는 이웃 판독이 다르면 가운데를 다시 읽는다. 기존 실험(S15P31E109-94)에서 판독 오류 10%이면 정밀도가 37%까지 떨어졌다. 판독 한 장의 오류가 상태 변화 두 번으로 보이기 때문이다.')),
  bullet(t('이번에 다루는 것: 확인 판독(1초·2초)과 이웃 평활화의 조합, 독립 오류와 몰린 오류')),
  bullet(t('이번에 다루지 않는 것: 이분 정지 간격과 점수 기반 배분(S15P31E109-98, 박재현), 실제 Gemini 판독')),

  h1('2. 정답 자료'),
  caption('표 1. 정답 자료'),
  table(['정답 세트', '영상', '경계', '분당 경계', '성격'], [
    ['Dataset/manifest.csv 개인 검수 라벨', '32', '419', '2.83 (평균)', 'B 개인 사람 검수'],
  ], [3226, 1000, 1000, 1600, 2200], { right: [1, 2] }),
  bullet(t('경계 정의: 첫 행을 뺀 각 구간의 시작 시각. 원본 이상치와 처리: 없음.')),

  h1('3. 방법과 비교 대상'),
  caption('표 2. 비교한 방법'),
  table(['이름', '무엇을 하는가', '역할'], [
    ['확인 판독 1초', '앞뒤와 모두 다른 판독 x는 x+1초를 읽고, 그 판독이 앞뒤와 같으면 x를 오판독으로 보고 쪼개지 않음', '제안'],
    ['확인 판독 2초', '같은 규칙, 확인 간격 2초', '변형'],
    ['기존 권고', '8초 간격 + S1 후보 ±2초를 1초 간격 → 이웃이 다르면 1초까지 이분', '비교 기준'],
    ['균일 1fps', '1초마다 판독', '기준선'],
    ['오류 0% 오라클', '판독이 모두 맞는다고 가정', '상한'],
  ], [2000, 5526, 1500]),
  bullet(t('바꾼 요인: 확인 규칙, 이웃 평활화 유무, 판독 오류 종류와 비율. 고정한 요인: 정답, S1 후보(S15P31E109-90 W35), 바닥 8초, 이분 정지 1초.')),
  bullet(t('확인 간격 1·2초는 미리 정한 값이며 결과를 보고 고르지 않았다.')),

  h1('4. 측정 방법'),
  bullet(t('평가 층: 판독 결과. 오라클이 프레임마다 사람 구간을 붙이고 정해진 확률로 오답을 넣는다. 독립 오류는 프레임마다 0/5/10/20/30%, 몰린 오류는 3초 구간 전체가 10/20% 확률로 같은 오답.')),
  bullet(t('매칭: 일대일 · 허용 오차 ±1·2·5초. 지표: 재현율, 정밀도, 분당 판독 프레임(확인 프레임 포함).')),

  h1('5. 결과'),
  caption('표 3. 오류 조건별 결과 (seed 3개 평균, 이웃 평활화 적용)'),
  table(['오류', '방법', '분당 판독 프레임', '재현율 ±5초', '정밀도 ±5초'], [
    ['없음', '균일 1fps', '60.05', '99.8%', '100%'],
    ['없음', '기존 권고', '23.08', '98.8%', '100%'],
    ['없음', '확인 1초', '23.13', '98.6%', '100%'],
    ['독립 10%', '기존 권고', '27.79', '99.1%', '64.8%'],
    ['독립 10%', '확인 1초', '25.68', '99.1%', '70.9%'],
    ['독립 20%', '기존 권고', '32.95', '99.4%', '36.8%'],
    ['독립 20%', '확인 1초', '29.69', '99.4%', '45.3%'],
    ['몰린 10%', '기존 권고', '27.18', '98.9%', '56.7%'],
    ['몰린 10%', '확인 1초', '26.99', '98.7%', '60.1%'],
  ], [1500, 2026, 1900, 1800, 1800], { right: [2, 3, 4], hot: [4] }),
  gap(),
  p(new ImageRun({ type: 'png', data: fs.readFileSync(path.join(RUN, 'confirm_noise.png')), transformation: { width: 600, height: 336 } }), { alignment: AlignmentType.CENTER, keepNext: true }),
  caption('그림 1. 독립 판독 오류율(%)별 경계 정밀도 ±5초(왼쪽)와 분당 판독 프레임(오른쪽). 초록이 확인 판독 1초, 실선이 이웃 평활화 적용.'),
  p(rich('**예상과 다른 결과:** 확인 간격을 2초로 늘리면 오류가 없어도 재현율 ±5초가 97.9%로 떨어져 1초보다 나쁘다.')),
  ...restart(),
  numbered(rich('**숫자:** 독립 오류 10%(seed 0)에서 평활화 후 가짜 경계가 254개에서 172개로, 판독 장수가 4,129장에서 3,775장으로 줄었다.')),
  numbered(rich('**이유:** 이웃 평활화(S4)는 가짜 경계만 지운다. 확인 판독은 S2 단계에서 오판독을 걸러 그쪽으로 쓰던 프레임까지 아낀다.')),
  numbered(rich('**의미:** 혼자 튀는 오류에는 S2와 S4 대책을 함께 쓴다. 몰린 오류는 확인 프레임도 같이 틀리므로 S3에서 막아야 한다.')),

  h1('6. 무엇을 놓쳤나 (사례)'),
  p(t('오류 0%에서 확인 1초가 놓친 경계 6개 전부다. 같은 코드로 다시 읽어 확인했다.'), { keepNext: true }),
  caption('표 4. 놓친 경계'),
  table(['영상', '시각', '사건', '결과', '원인'], [
    ['계란채소치즈볶음 dccab305e722', '1:09', '채소 넣기(1초) → 익히기', '확인 판독만 놓침', '1초 구간 판독을 오판독으로 지움'],
    ['파스타 4dfe8fdaf17a', '4:28', '파르메산 → 그대로 익히기(끝 2.0초)', '기존 권고도 놓침', '마지막 판독 265.5초 뒤 미관측'],
    ['리조또 aa528944a4a3', '6:33', '파르메산 → 그대로 익히기(끝 2.3초)', '기존 권고도 놓침', '마지막 판독 392.0초 뒤 미관측'],
    ['리조또 ae125f5dd5b3', '5:06', '불 끄기 → 파르메산(끝 4.8초)', '기존 권고도 놓침', '마지막 판독 304.0초 뒤 미관측'],
    ['파스타 d9d173a08b13', '6:02', '파르메산 → 그대로 익히기(끝 1.8초)', '기존 권고도 놓침', '마지막 판독 360.0초 뒤 미관측'],
    ['필라프 e65db103d9c6', '3:46', '볶음밥 익히기 → 채소 넣기(끝 5.0초)', '기존 권고도 놓침', '마지막 판독 224.0초 뒤 미관측'],
  ], [2300, 700, 2526, 1500, 2000]),
  bullet(t('원인별 비율: 관측 안 함 5개(83%, 영상 끝 마지막 구간) · 구간화 1개(17%, 확인 판독이 1초 구간을 지움).')),
  bullet(t('8초 격자가 영상 길이로 나누어떨어지지 않아, 마지막 구간이 짧고 근처에 S1 후보가 없으면 아무도 읽지 않는다. 조리 영상은 끝부분에 "치즈 넣기 → 마무리" 같은 짧은 단계가 몰리기 쉽다.')),

  h1('7. 다음 단계에 주는 것 (제안)'),
  bullet(rich('**S2:** 기존 권고 2단계에 "앞뒤와 모두 다른 판독은 1초 옆 프레임으로 확인한 뒤 쪼갠다"를 추가한다. 1차 판독에 영상 마지막 프레임을 넣는다.')),
  bullet(rich('**S3:** 실제 오류의 45%가 젓기 혼동(S15P31E109-100)으로 몰린 유형이다. 판독 어휘와 프롬프트 개선이 우선이다.')),
  bullet(rich('**팀 결정이 필요한 것:** 두 규칙의 권고 반영 여부, 실제 Gemini로 확인 판독을 켜고 끈 비교 여부(유료 호출 승인 필요).')),

  h1('8. 한계'),
  bullet(t('반복: 판독 오류 seed 3개, 영상 32편, 실행 1회.')),
  bullet(t('정답: 개인 사람 검수 라벨이며 팀 합의본이 아니다. 사람 간 경계 차이는 측정하지 않았다.')),
  bullet(t('측정하지 않은 것: 실제 VLM의 오류 분포. 영상 끝 판독 추가의 효과는 아직 시뮬레이션하지 않았다.')),

  h1('9. 재현'),
  caption('표 5. 재현 정보'),
  table(['항목', '값'], [
    ['실행 명령', 'python experiments/frame_sampling/20261021_S15P31E109-124_s2_confirm_read/run.py --run-id 20261021_v1'],
    ['입력 해시', 'runs/20261021_v1/protocol.json (manifest, S1 예측, 라벨 32개)'],
    ['설정 파일', 'config.yaml (기준 시뮬레이터 설정은 S15P31E109-94 config.yaml)'],
    ['결과 위치', 'runs/20261021_v1/ (summary.csv, results.csv, confirm_noise.svg)'],
    ['원고', 'research/decisions/20261021_S2_확인판독_실험결과.md (이 Word 판은 report/build_result_docx.js로 생성)'],
  ], [2200, W - 2200]),

  h1('10. 정정 이력'),
  caption('표 6. 정정 이력'),
  table(['날짜', '바꾼 곳', '이유', '수치·판단 영향'], [
    ['2026-10-22', 'v2 양식 재구성, 6절 추가 (S15P31E109-127)', '공통 규칙 v2 적용', '측정값 변경 없음. 재현율 열을 평활화 기준으로 통일. 영상 끝 원인·제안 추가'],
    ['2026-10-22', '비교 기준 칸 분리, 원인 분류 표기, 후속 결과 추가 (S15P31E109-137)', '진미리 피드백, 실제 판독 파일럿(S15P31E109-135)', '측정값 변경 없음. 채택 제안 → 보류 제안'],
  ], [1300, 2900, 1800, 3026]),
];

const doc = new Document({
  creator: 'Robotable team', title: 'S2 확인 판독 실험 결과',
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
    headers: { default: new Header({ children: [p(t('로보터블 · S2 확인 판독 실험 결과', { size: 16, color: MUTED }), { alignment: AlignmentType.RIGHT })] }) },
    footers: { default: new Footer({ children: [p(new TextRun({ children: [PageNumber.CURRENT], font: FONT, size: 16, color: MUTED }), { alignment: AlignmentType.CENTER })] }) },
    children: [...cover, ...body],
  }],
});

Packer.toBuffer(doc).then((buf) => { fs.writeFileSync(OUT, buf); console.log(OUT); });
