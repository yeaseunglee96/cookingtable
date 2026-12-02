// Builds template D: bento cards (.docx). Rounded-card look via shaded borderless tables, mono uppercase labels, big mono numbers.
const fs = require('fs');
const path = require('path');
const {
  Document, Packer, Paragraph, TextRun, AlignmentType, Table, TableRow, TableCell, WidthType, BorderStyle,
  ShadingType, ImageRun, PageBreak, Footer, PageNumber, VerticalAlign, LevelFormat,
} = require('docx');

const FONT = 'Malgun Gothic';
const MONO = 'Consolas';
const INK = '111111', INK2 = '4A4A48', INK3 = '8D8C88', LINE = 'E6E5E2', SOFT = 'F6F6F4', POS = '1F9D55';
const PAGE_BG = 'EDECEA';
const W = 9638, GAP = 240, HALF = (W - GAP) / 2;

const t = (text, o = {}) => new TextRun({ text, font: o.mono ? MONO : FONT, color: INK, size: 20, ...o });
const ph = (text) => new TextRun({ text: ` ${text} `, font: FONT, size: 19, color: INK3, underline: { type: 'dash', color: INK3 } });
const p = (children, o = {}) => new Paragraph({ children: [].concat(children), spacing: { after: 80, line: 300 }, ...o });
const none = { style: BorderStyle.NONE, size: 0, color: 'FFFFFF' };
const noBorders = { top: none, bottom: none, left: none, right: none, insideHorizontal: none, insideVertical: none };
const eyebrow = (text) => p(t(text.toUpperCase(), { mono: true, size: 15, color: INK3, characterSpacing: 30 }), { spacing: { after: 100 } });
const big = (text, sub) => p([t(text, { mono: true, size: 64 }), ...(sub ? [t(sub, { mono: true, size: 30, color: INK3 })] : [])], { spacing: { after: 40, line: 240 } });
const img = (file, w, h) => p(new ImageRun({ type: 'png', data: fs.readFileSync(path.join(__dirname, file)), transformation: { width: w, height: h } }), { spacing: { after: 60 } });
const note = (children) => new Paragraph({ numbering: { reference: 'arrow', level: 0 }, spacing: { after: 70, line: 300 }, children: [].concat(children) });
const chip = (text, solid = false) => t(` ${text} `, { mono: true, size: 17, color: solid ? 'FFFFFF' : INK, shading: { type: ShadingType.CLEAR, fill: solid ? INK : SOFT, color: 'auto' } });
const foot = (left, right) => new Table({
  width: { size: 100, type: WidthType.PERCENTAGE }, borders: noBorders,
  rows: [new TableRow({ children: [
    new TableCell({ borders: noBorders, children: [p(t(left.toUpperCase(), { mono: true, size: 15, color: INK3 }), { spacing: { after: 0 } })] }),
    new TableCell({ borders: noBorders, children: [p(t(right.toUpperCase(), { mono: true, size: 15, color: INK3 }), { alignment: AlignmentType.RIGHT, spacing: { after: 0 } })] }),
  ] })],
});

// a card = one white cell with soft border on the grey page
const cardCell = (width, kids) => new TableCell({
  width: { size: width, type: WidthType.DXA },
  borders: { top: { style: BorderStyle.SINGLE, size: 4, color: LINE }, bottom: { style: BorderStyle.SINGLE, size: 4, color: LINE }, left: { style: BorderStyle.SINGLE, size: 4, color: LINE }, right: { style: BorderStyle.SINGLE, size: 4, color: LINE } },
  shading: { type: ShadingType.CLEAR, fill: 'FFFFFF', color: 'auto' },
  margins: { top: 260, bottom: 260, left: 300, right: 300 }, children: kids,
});
const spacerCell = (width) => new TableCell({ width: { size: width, type: WidthType.DXA }, borders: noBorders, children: [new Paragraph({ children: [] })] });
const full = (kids) => new Table({ width: { size: W, type: WidthType.DXA }, columnWidths: [W], borders: noBorders, rows: [new TableRow({ children: [cardCell(W, kids)] })] });
const pair = (left, right) => new Table({
  width: { size: W, type: WidthType.DXA }, columnWidths: [HALF, GAP, HALF], borders: noBorders,
  rows: [new TableRow({ children: [cardCell(HALF, left), spacerCell(GAP), cardCell(HALF, right)] })],
});
const gap = () => p('', { spacing: { after: 0, line: 200 } });

function rows(headers, data, widths, hot = -1) {
  const b = { style: BorderStyle.SINGLE, size: 4, color: LINE };
  const cell = (c, head, i, isHot) => new TableCell({
    width: { size: widths[i], type: WidthType.DXA }, borders: { top: none, left: none, right: none, bottom: b },
    margins: { top: 70, bottom: 70, left: 0, right: 100 },
    children: [p(c.startsWith('[') ? ph(c.slice(1, -1)) : head ? t(c.toUpperCase(), { mono: true, size: 15, color: INK3 }) : t((isHot && i === 0 ? '● ' : '') + c, { size: 18, bold: isHot, mono: i > 0 }),
      { alignment: i > 0 ? AlignmentType.RIGHT : AlignmentType.LEFT, spacing: { after: 0 } })],
  });
  return new Table({ width: { size: widths.reduce((a, c) => a + c, 0), type: WidthType.DXA }, columnWidths: widths, borders: noBorders,
    rows: [new TableRow({ children: headers.map((h, i) => cell(h, true, i)) }), ...data.map((r, ri) => new TableRow({ children: r.map((c, i) => cell(c, false, i, ri === hot)) }))] });
}
function kv(pairs) {
  const k = 1300, b = { style: BorderStyle.SINGLE, size: 4, color: LINE };
  return new Table({ width: { size: HALF - 600, type: WidthType.DXA }, columnWidths: [k, HALF - 600 - k], borders: noBorders,
    rows: pairs.map(([key, val], i) => new TableRow({ children: [
      new TableCell({ width: { size: k, type: WidthType.DXA }, borders: { top: i ? b : none, bottom: none, left: none, right: none }, margins: { top: 70, bottom: 70 }, children: [p(t(key.toUpperCase(), { mono: true, size: 15, color: INK3 }), { spacing: { after: 0 } })] }),
      new TableCell({ width: { size: HALF - 600 - k, type: WidthType.DXA }, borders: { top: i ? b : none, bottom: none, left: none, right: none }, margins: { top: 70, bottom: 70 }, children: [p([].concat(val), { spacing: { after: 0 } })] }),
    ] })) });
}

const children = [
  full([
    p(chip('BENCHMARK · S15P31E109-00'), { alignment: AlignmentType.CENTER, spacing: { after: 220 } }),
    p(t('[실험 제목]', { bold: true, size: 48 }), { alignment: AlignmentType.CENTER, spacing: { after: 160 } }),
    p([t('[영상 · 모델 · 날짜] · 작성자 ', { size: 19, color: INK2 }), ph('실제 작성자')], { alignment: AlignmentType.CENTER, spacing: { after: 220 } }),
    p([chip('상태 · [초안/검토 중/확정]'), t('   '), chip('참조 · [사람 정답 여부]'), t('   '), chip('결과 →', true)], { alignment: AlignmentType.CENTER, spacing: { after: 0 } }),
  ]),
  gap(),
  pair([
    eyebrow('연구 질문 · 요약'),
    p(t(' [같은 토큰 예산에서 어떤 방법이 경계를 가장 잘 찾나?] ', { size: 19, color: 'FFFFFF', shading: { type: ShadingType.CLEAR, fill: INK, color: 'auto' } }), { alignment: AlignmentType.RIGHT, spacing: { after: 160 } }),
    p(t('예) tw_finch_level0이 종합 0.941로 1위. 균등 추출 기준(0.926)보다 0.015 높지만, 상위 10개가 0.91~0.94에 몰려 있어 아직 채택하지 않는다.', { size: 19, color: INK2 })),
    p([chip('▤ RANKING.CSV'), t('  '), chip('▤ REFERENCE.JSON')], { spacing: { before: 80, after: 120 } }),
    p([t('권고 · ', { size: 18, color: INK2 }), ph('다음 실험 한 줄')]),
    eyebrow('남은 확인'),
    p([chip('[영상 수 늘려 재확인]'), t('  '), chip('[사람 라벨로 재평가]')]),
  ], [
    eyebrow('Composite · Rank 1'),
    big('0.941'),
    p(t('+0.015 vs uniform_frames 기준', { mono: true, size: 17, color: POS }), { spacing: { after: 100 } }),
    img('fig_spark.png', 250, 89),
    foot('Rank 1 → 30', '0.941 → 0.880'),
    p('', { spacing: { after: 200 } }),
    eyebrow('Conditions ≥ 0.90'),
    big('12', ' / 77'),
    img('fig_matrix.png', 250, 105),
    foot('● 1위 · ■ 0.90 이상', '나머지 65'),
  ]),
  gap(),
  full([eyebrow('Stage timeline · 0–986 s'), img('fig_timeline.png', 570, 226)]),
  gap(),
  pair([
    eyebrow('Ranking · Top 6'),
    rows(['조건', 'F1', 'IoU', '종합'], [
      ['tw_finch_level0', '0.857', '0.965', '0.941'], ['clip_two_window_5s', '0.857', '0.936', '0.931'],
      ['visual_change_peaks', '0.857', '0.935', '0.931'], ['uniform_frames (기준)', '0.857', '0.921', '0.926'],
      ['[ ]', '[ ]', '[ ]', '[ ]'],
    ], [1900, 600, 600, 600], 0),
    p('', { spacing: { after: 60 } }),
    foot('F1 = 경계 ±5초', '종합 = (F1+IoU+1−누락)/3'),
  ], [
    eyebrow('Setup'),
    kv([
      ['Model', t('gemini-3.8-flash · medium', { mono: true, size: 17 })],
      ['Video', ph('요리 · 길이 · OID 12자리')],
      ['Budget', ph('호출 수 · 토큰 범위')],
      ['Repeat', ph('조건당 N회')],
    ]),
    p('', { spacing: { after: 120 } }),
    eyebrow('Limits'),
    note(ph('영상 수 · 반복 측정')), note(ph('참조 라벨 성격')), note(ph('다음 단계')),
  ]),
  gap(),
  full([
    eyebrow('Reproduce'),
    p([chip('● REPRODUCE'), t('  '), chip('[RANKING.CSV] ✓'), t('  '), chip('[RUNNER.PY]'), t('  '), chip('[COMMIT 7자리]', true)]),
  ]),
  new Paragraph({ children: [new PageBreak()] }),
  full([
    eyebrow('Writing rules · 제출본에서 삭제'),
    note(t('카드 순서 고정: 표지 → 질문·요약 → 핵심 숫자 → 분포 → 타임라인 → 표 → 설정·한계 → 재현.', { size: 19 })),
    note(t('라벨은 Consolas 영문 대문자, 본문은 맑은 고딕. 숫자는 Consolas 32pt.', { size: 19 })),
    note(t('색은 흑백. 녹색(#1F9D55)은 "기준보다 좋음"과 참조 경계 표시에만 쓴다.', { size: 19 })),
    note(t('그림은 make_figures.py로 다시 만든다: 추세선 · 점 매트릭스 · 단계 타임라인.', { size: 19 })),
    note(t('점선 밑줄은 채울 자리. 기록이 없으면 "미기록"으로 쓴다.', { size: 19 })),
  ]),
];

const doc = new Document({
  creator: 'Robotable team', title: '벤치마크·방법론 보고서 양식 D (벤토 카드)',
  background: { color: PAGE_BG },
  styles: { default: { document: { run: { font: FONT, size: 20, color: INK } } } },
  numbering: { config: [{ reference: 'arrow', levels: [{ level: 0, format: LevelFormat.BULLET, text: '→', alignment: AlignmentType.LEFT,
    style: { paragraph: { indent: { left: 320, hanging: 280 } }, run: { color: INK3, font: MONO } } }] }] },
  sections: [{
    properties: { page: { margin: { top: 900, bottom: 900, left: 1134, right: 1134 } } },
    footers: { default: new Footer({ children: [p([t('ROBOTABLE · 양식 D    ', { mono: true, size: 14, color: INK3 }), new TextRun({ children: [PageNumber.CURRENT], font: MONO, size: 14, color: INK3 })], { alignment: AlignmentType.RIGHT })] }) },
    children,
  }],
});

Packer.toBuffer(doc).then((buf) => {
  const out = process.argv[2] || path.join(__dirname, '벤치마크_방법론_보고서_양식_D_벤토.docx');
  fs.writeFileSync(out, buf);
  console.log(out);
});
