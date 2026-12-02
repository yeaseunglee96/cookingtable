// Builds template C: research run sheet (.docx). Numbered sections, flame accent, stage timeline as the main figure.
const fs = require('fs');
const path = require('path');
const {
  Document, Packer, Paragraph, TextRun, AlignmentType, Table, TableRow, TableCell, WidthType, BorderStyle,
  ShadingType, ImageRun, Footer, Header, PageNumber, VerticalAlign, LevelFormat,
} = require('docx');

const FONT = 'Malgun Gothic';
const MONO = 'Consolas';
const INK = '16201F', INK2 = '44504E', INK3 = '74807D', LINE = 'D8DDDB', BG = 'F5F6F4';
const ACCENT = 'D2561C', ACCENT_SOFT = 'FBE6DA';
const W = 9638; // A4 text width with 2.0cm margins

const t = (text, o = {}) => new TextRun({ text, font: o.mono ? MONO : FONT, color: INK, size: 21, ...o });
const ph = (text) => new TextRun({ text: ` ${text} `, font: FONT, size: 20, color: INK3, shading: { type: ShadingType.CLEAR, fill: 'EEF1EF', color: 'auto' }, underline: { type: 'dash', color: INK3 } });
const p = (children, o = {}) => new Paragraph({ children: [].concat(children), spacing: { after: 100, line: 320 }, ...o });
const none = { style: BorderStyle.NONE, size: 0, color: 'FFFFFF' };
const line = { style: BorderStyle.SINGLE, size: 4, color: LINE };
const box = { top: line, bottom: line, left: line, right: line };

let n = 0;
const section = (title, hint) => new Paragraph({
  spacing: { before: 480, after: 180 }, keepNext: true,
  children: [
    new TextRun({ text: String(++n).padStart(2, '0') + '  ', font: MONO, bold: true, size: 22, color: ACCENT }),
    new TextRun({ text: title, font: FONT, bold: true, size: 32, color: INK }),
    ...(hint ? [new TextRun({ text: '    ' + hint, font: FONT, size: 17, color: INK3 })] : []),
  ],
});
const caption = (text) => p(t(text, { size: 17, color: INK3 }), { spacing: { before: 60, after: 200 } });
const img = (file, w, h) => p(new ImageRun({ type: 'png', data: fs.readFileSync(path.join(__dirname, file)), transformation: { width: w, height: h } }), { alignment: AlignmentType.CENTER });
const bullet = (children) => new Paragraph({ numbering: { reference: 'dash', level: 0 }, spacing: { after: 80, line: 320 }, children: [].concat(children) });

// key/value box (defs)
function defs(rows) {
  const k = 2300;
  return new Table({
    width: { size: W, type: WidthType.DXA }, columnWidths: [k, W - k],
    borders: { ...box, insideHorizontal: line, insideVertical: none },
    rows: rows.map(([key, val]) => new TableRow({ children: [
      new TableCell({ width: { size: k, type: WidthType.DXA }, margins: { top: 90, bottom: 90, left: 160, right: 120 }, children: [p(t(key, { size: 19, color: INK3 }), { spacing: { after: 0 } })] }),
      new TableCell({ width: { size: W - k, type: WidthType.DXA }, margins: { top: 90, bottom: 90, left: 120, right: 160 }, children: [p([].concat(val), { spacing: { after: 0 } })] }),
    ] })),
  });
}
// data table with tinted header and optional highlighted row
function table(headers, rows, widths, numeric = [], hotRow = -1) {
  const cell = (c, head, i, hot) => new TableCell({
    width: { size: widths[i], type: WidthType.DXA }, verticalAlign: VerticalAlign.CENTER,
    shading: head ? { type: ShadingType.CLEAR, fill: BG, color: 'auto' } : hot ? { type: ShadingType.CLEAR, fill: ACCENT_SOFT, color: 'auto' } : undefined,
    borders: { top: line, bottom: line, left: i === 0 && hot ? { style: BorderStyle.SINGLE, size: 18, color: ACCENT } : none, right: none },
    margins: { top: 80, bottom: 80, left: 140, right: 140 },
    children: [p(typeof c === 'string' ? (c.startsWith('[') ? ph(c.slice(1, -1)) : t(c, { size: head ? 17 : 19, color: head ? INK3 : INK, mono: numeric.includes(i) && !head })) : c,
      { alignment: numeric.includes(i) ? AlignmentType.RIGHT : AlignmentType.LEFT, spacing: { after: 0 } })],
  });
  return new Table({
    width: { size: widths.reduce((a, b) => a + b, 0), type: WidthType.DXA }, columnWidths: widths,
    rows: [new TableRow({ tableHeader: true, children: headers.map((h, i) => cell(h, true, i)) }),
      ...rows.map((r, ri) => new TableRow({ children: r.map((c, i) => cell(c, false, i, ri === hotRow)) }))],
  });
}
// KPI strip
function kpis(items) {
  const w = Math.floor(W / items.length);
  return new Table({
    width: { size: w * items.length, type: WidthType.DXA }, columnWidths: items.map(() => w),
    borders: { ...box, insideVertical: line, insideHorizontal: none },
    rows: [new TableRow({ children: items.map(([v, label, hot]) => new TableCell({
      width: { size: w, type: WidthType.DXA }, margins: { top: 140, bottom: 140, left: 200, right: 120 },
      children: [p(t(v, { mono: true, size: 40, color: hot ? ACCENT : INK }), { spacing: { after: 20 } }), p(t(label, { size: 17, color: INK2 }), { spacing: { after: 0 } })],
    })) })],
  });
}
// orange notice box
const notice = (label, text) => new Table({
  width: { size: W, type: WidthType.DXA }, columnWidths: [W], borders: { top: none, bottom: none, left: none, right: none },
  rows: [new TableRow({ children: [new TableCell({
    width: { size: W, type: WidthType.DXA }, shading: { type: ShadingType.CLEAR, fill: ACCENT_SOFT, color: 'auto' },
    margins: { top: 140, bottom: 140, left: 220, right: 220 },
    children: [p([t(label + '   ', { mono: true, bold: true, size: 18, color: ACCENT }), t(text, { size: 20 })], { spacing: { after: 0 } })],
  })] })],
});

const children = [
  p(t('BENCHMARK · S15P31E109-00', { mono: true, bold: true, size: 19, color: ACCENT }), { spacing: { after: 120 } }),
  p(t('[실험 제목]', { bold: true, size: 52 }), { spacing: { after: 240, line: 300 } }),
  table(['작성자', '날짜 · 버전', '상태', '실험 폴더'], [['[실제 작성자]', '[YYYY-MM-DD · v1.0]', '[초안 / 검토 중 / 확정]', '[experiments/<주제>/<실험>/]']], [1900, 2100, 2000, 3638]),
  p('', { spacing: { after: 120 } }),
  notice('참조 라벨', '[예) Codex 시각 검토로 만든 참조 경계. 독립된 사람 정답이 아니므로 사람 검수 라벨로 다시 확인해야 한다.]'),
  p('', { border: { bottom: { style: BorderStyle.SINGLE, size: 12, color: INK, space: 6 } }, spacing: { after: 0 } }),

  section('요약', '3~5문장, 숫자 포함'),
  p(t('예) 불고기 영상 1편(986초)에서 경계 탐지 77개 조건을 비교했다. tw_finch_level0이 종합 0.941로 1위였고, 균등 추출 기준(0.926)보다 0.015 높았다. 상위 10개가 0.91~0.94에 몰려 있어 영상을 늘려 다시 확인하기 전에는 채택하지 않는다.', { size: 23 })),
  kpis([['0.941', '1위 종합 점수', true], ['0.926', '기준선 · 균등 추출'], ['77', '비교 조건'], ['986s', '영상 길이 · 1편']]),

  section('연구 질문'),
  p(ph('이 실험이 답하는 질문 한 문장')),
  p([t('이전 실험: ', { color: INK2 }), ph('폴더 → 폴더 → 이 실험')]),

  section('설정'),
  defs([
    ['모델', t('gemini-3.8-flash · thinking medium', { mono: true, size: 20 })],
    ['입력 영상', ph('요리 · 길이 · 프레임 후보 수 · OID 앞 12자리')],
    ['호출 예산', ph('조건당 호출 수, 입력 토큰 범위')],
    ['비교 계열', ph('baseline, temporal_structure, …')],
    ['반복', ph('조건당 N회')],
  ]),

  section('평가 지표', '팀 공통 정의 · 바꾸면 이유 기록'),
  table(['지표', '정의', '좋은 방향'], [
    ['경계 F1 (±5초)', '예측 경계가 정답 경계 5초 이내면 적중. 정밀도와 재현율의 조화평균', '높을수록'],
    ['평균 구간 IoU', '정답·예측 구간의 겹친 길이 ÷ 합친 길이의 평균', '높을수록'],
    ['단계 누락률', '정답 단계 중 예측에 없는 비율', '낮을수록'],
    ['종합 점수', '(F1 + IoU + (1 − 누락률)) ÷ 3', '높을수록'],
    ['입력 토큰 · 호출 수', '기록이 없으면 0이 아니라 "미기록"', '낮을수록'],
  ], [2400, 5638, 1600]),

  section('결과'),
  p(t('예) 참조 경계(점선)와 비교하면 두 방법 모두 7개 경계를 같은 순서로 찾았다. 차이는 경계 위치의 몇 초에서 난다.')),
  img('fig_timeline.png', 600, 238),
  caption('그림 1. 단계 타임라인 (0~986초). 점선 = 참조 경계. 단계 색은 모든 보고서에서 같게 쓴다.'),
  img('fig_dotplot.png', 600, 343),
  caption('그림 2. 종합 점수 상위 10개 조건 (가로축 0.90~0.95).'),
  table(['순위', '조건', '계열', '경계 F1', 'IoU', '종합', '입력 토큰'], [
    ['1', 'tw_finch_level0', 'temporal_structure', '0.857', '0.965', '0.941', '204,680'],
    ['7', 'uniform_frames (기준)', 'baseline', '0.857', '0.921', '0.926', '230,844'],
    ['[ ]', '[ ]', '[ ]', '[ ]', '[ ]', '[ ]', '[ ]'],
  ], [700, 2438, 2000, 1100, 1000, 1000, 1400], [0, 3, 4, 5, 6], 0),
  caption('표 1. 조건별 결과, 종합 점수 내림차순. 강조 행 = 1위.'),

  section('해석과 한계'),
  bullet(ph('영상 수 · 요리 종류 · 카메라 구도')),
  bullet(ph('차이가 의미 있는 크기인가 · 반복 측정 여부')),
  bullet(ph('참조 라벨의 성격')),
  bullet(ph('다음 단계')),

  section('재현 정보'),
  defs([
    ['코드 커밋', ph('git rev-parse HEAD')],
    ['실행 코드', ph('runner.py 경로')],
    ['결과 파일', ph('ranking.csv · results/<조건>/result.json')],
    ['참조 라벨', ph('reference.json 또는 labels.csv · 해시')],
    ['비용 기록', ph('토큰 · 호출 수 — 없으면 "미기록"')],
  ]),

  section('작성 규칙', '제출본에서 삭제'),
  bullet(t('한 문서에 한 질문. 섹션 순서 01~07 고정. 요약을 맨 앞에 두고 숫자를 넣는다.')),
  bullet(t('머리말 아래 주황 상자에 참조 라벨의 출처를 쓴다. 모델·어시스턴트 라벨은 "사람 정답 아님"을 밝힌다.')),
  bullet(t('글꼴: 본문 맑은 고딕 10.5pt, 섹션 제목 16pt 굵게, 번호·숫자·경로는 Consolas.')),
  bullet(t('그래프: 단계 구간은 타임라인, 점수 비교는 점 그래프, 설정 변화는 선 그래프. 강조는 주황(#D2561C) 한 가지.')),
  bullet(t('단계 색은 make_figures.py의 STAGES를 그대로 쓴다. 채울 자리(점선 밑줄)는 실제 값으로 바꾼다.')),
];

const doc = new Document({
  creator: 'Robotable team', title: '벤치마크·방법론 보고서 양식 C (연구 노트형)',
  styles: { default: { document: { run: { font: FONT, size: 21, color: INK } } } },
  numbering: { config: [{ reference: 'dash', levels: [{ level: 0, format: LevelFormat.BULLET, text: '—', alignment: AlignmentType.LEFT,
    style: { paragraph: { indent: { left: 360, hanging: 300 } }, run: { color: INK3 } } }] }] },
  sections: [{
    properties: { page: { margin: { top: 1200, bottom: 1100, left: 1134, right: 1134 } } },
    headers: { default: new Header({ children: [p(t('ROBOTABLE / 양식 C', { mono: true, size: 15, color: INK3 }), { alignment: AlignmentType.RIGHT })] }) },
    footers: { default: new Footer({ children: [p(new TextRun({ children: [PageNumber.CURRENT], font: MONO, size: 15, color: INK3 }), { alignment: AlignmentType.RIGHT })] }) },
    children,
  }],
});

Packer.toBuffer(doc).then((buf) => {
  const out = process.argv[2] || path.join(__dirname, '벤치마크_방법론_보고서_양식_C_연구노트.docx');
  fs.writeFileSync(out, buf);
  console.log(out);
});
