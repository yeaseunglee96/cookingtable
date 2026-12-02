// Builds template B: monochrome, resume-style benchmark/methodology report (.docx).
const fs = require('fs');
const path = require('path');
const {
  Document, Packer, Paragraph, TextRun, AlignmentType, Table, TableRow, TableCell, WidthType,
  BorderStyle, ImageRun, PageBreak, Footer, PageNumber, LevelFormat, VerticalAlign,
} = require('docx');

const FONT = 'Malgun Gothic';
const MONO = 'Consolas';
const INK = '1F2123', INK2 = '3C4044', INK3 = '6A7075', RULE = 'AEB3B6', FILL = 'E6E7E7';
const W = 9638; // A4 text width with 2.0cm margins
const LABEL_W = 2400;

const t = (text, o = {}) => new TextRun({ text, font: o.mono ? MONO : FONT, color: INK2, size: 21, ...o });
const ph = (text) => t(`[${text}]`, { italics: true, color: INK3 });
const p = (children, o = {}) => new Paragraph({ children: [].concat(children), spacing: { after: 80, line: 300 }, ...o });
const none = { style: BorderStyle.NONE, size: 0, color: 'FFFFFF' };
const noBorders = { top: none, bottom: none, left: none, right: none, insideHorizontal: none, insideVertical: none };

// rule with a small square at the right end
const rule = () => new Paragraph({
  border: { bottom: { style: BorderStyle.SINGLE, size: 4, color: RULE, space: 1 } },
  alignment: AlignmentType.RIGHT, spacing: { before: 120, after: 240 },
  children: [new TextRun({ text: '□', font: FONT, size: 14, color: INK3 })],
});
const label = (en, ko) => [
  p(new TextRun({ text: en.toUpperCase(), font: FONT, size: 15, color: INK3, characterSpacing: 40 }), { spacing: { after: 20 } }),
  p(new TextRun({ text: ko.split(' · ')[0], font: FONT, bold: true, size: 25, color: INK }), { spacing: { after: 60 } }),
];
const itemHead = (text) => p(new TextRun({ text: text.toUpperCase(), font: FONT, bold: true, size: 18, color: INK, characterSpacing: 16 }), { spacing: { after: 20 } });
const itemSub = (text) => p(t(text, { size: 19, color: INK2, mono: !text.startsWith('[') }), { spacing: { after: 40 } });
const bullet = (children) => new Paragraph({ numbering: { reference: 'sq', level: 0 }, spacing: { after: 60, line: 300 }, children: [].concat(children) });

// label rail row: left label (30%), right content
function row(en, ko, content) {
  return new Table({
    width: { size: W, type: WidthType.DXA }, columnWidths: [LABEL_W, W - LABEL_W], borders: noBorders,
    rows: [new TableRow({ children: [
      new TableCell({ width: { size: LABEL_W, type: WidthType.DXA }, borders: noBorders, children: label(en, ko) }),
      new TableCell({ width: { size: W - LABEL_W, type: WidthType.DXA }, borders: noBorders, children: content }),
    ] })],
  });
}

// data table: header underline, light row rules, no vertical lines
function dataTable(headers, rows, widths, numeric = []) {
  const cell = (text, head, i) => new TableCell({
    width: { size: widths[i], type: WidthType.DXA },
    borders: { top: none, left: none, right: none, bottom: { style: BorderStyle.SINGLE, size: head ? 8 : 4, color: head ? INK2 : FILL } },
    margins: { top: 50, bottom: 50, left: 40, right: 80 }, verticalAlign: VerticalAlign.CENTER,
    children: [p(text.startsWith('[') ? ph(text.slice(1, -1)) : head
      ? new TextRun({ text: text.toUpperCase(), font: FONT, bold: true, size: 17, color: INK, characterSpacing: 10 })
      : t(text, { size: 19, mono: numeric.includes(i) }), { alignment: numeric.includes(i) ? AlignmentType.RIGHT : AlignmentType.LEFT, spacing: { after: 0 } })],
  });
  const total = widths.reduce((a, b) => a + b, 0);
  return new Table({
    width: { size: total, type: WidthType.DXA }, columnWidths: widths,
    rows: [new TableRow({ tableHeader: true, children: headers.map((h, i) => cell(h, true, i)) }),
      ...rows.map((r) => new TableRow({ children: r.map((c, i) => cell(c, false, i)) }))],
  });
}

// gauge: name | bar (filled + empty cell) | value
function gauges(items, total = W - LABEL_W) {
  const nameW = 2900, barW = 2600, valW = total - nameW - barW;
  const thin = { style: BorderStyle.SINGLE, size: 4, color: INK3 };
  return new Table({
    width: { size: total, type: WidthType.DXA }, columnWidths: [nameW, barW, valW], borders: noBorders,
    rows: items.map(([name, value, frac, hot]) => {
      const filled = Math.max(1, Math.round(barW * frac));
      return new TableRow({ children: [
        new TableCell({ width: { size: nameW, type: WidthType.DXA }, borders: noBorders, children: [p(t(name, { size: 19, bold: hot, color: hot ? INK : INK2 }), { spacing: { after: 30 } })] }),
        new TableCell({ width: { size: barW, type: WidthType.DXA }, borders: noBorders, verticalAlign: VerticalAlign.CENTER, children: [
          new Table({ width: { size: barW, type: WidthType.DXA }, columnWidths: [filled, Math.max(1, barW - filled)],
            rows: [new TableRow({ height: { value: 150, rule: 'exact' }, children: [
              new TableCell({ width: { size: filled, type: WidthType.DXA }, shading: { fill: hot ? INK : INK2, color: 'auto', type: 'clear' }, borders: { top: thin, bottom: thin, left: thin, right: none }, children: [new Paragraph({ children: [] })] }),
              new TableCell({ width: { size: Math.max(1, barW - filled), type: WidthType.DXA }, borders: { top: thin, bottom: thin, right: thin, left: none }, children: [new Paragraph({ children: [] })] }),
            ] })] }),
        ] }),
        new TableCell({ width: { size: valW, type: WidthType.DXA }, borders: noBorders, children: [p(t(value, { mono: true, size: 19 }), { alignment: AlignmentType.RIGHT, spacing: { after: 30 } })] }),
      ] });
    }),
  });
}
const img = (file, w, h) => p(new ImageRun({ type: 'png', data: fs.readFileSync(path.join(__dirname, file)), transformation: { width: w, height: h } }));
const cap = (text) => p(new TextRun({ text: text.toUpperCase(), font: FONT, size: 17, color: INK3, characterSpacing: 16 }), { spacing: { before: 60, after: 160 } });

const mast = new Table({
  width: { size: W, type: WidthType.DXA }, columnWidths: [6200, W - 6200], borders: noBorders,
  rows: [new TableRow({ children: [
    new TableCell({ width: { size: 6200, type: WidthType.DXA }, borders: noBorders, verticalAlign: VerticalAlign.BOTTOM, children: [
      p(new TextRun({ text: '[실험 제목]', font: FONT, bold: true, size: 52, color: INK, characterSpacing: 20 }), { spacing: { after: 80, line: 260 } }),
      p(new TextRun({ text: 'BENCHMARK REPORT · S15P31E109-00', font: FONT, size: 18, color: INK2, characterSpacing: 60 })),
    ] }),
    new TableCell({ width: { size: W - 6200, type: WidthType.DXA }, borders: noBorders, verticalAlign: VerticalAlign.BOTTOM, children: [
      p(ph('작성자 이름 — 실제 작성자만'), { alignment: AlignmentType.RIGHT, spacing: { after: 20 } }),
      p(ph('YYYY-MM-DD · v1.0'), { alignment: AlignmentType.RIGHT, spacing: { after: 20 } }),
      p(t('experiments/<주제>/<실험>/', { mono: true, size: 16, color: INK3 }), { alignment: AlignmentType.RIGHT, spacing: { after: 0 } }),
    ] }),
  ] })],
});

const children = [
  mast, rule(),
  row('Summary', '요약 · 3~5줄', [
    p([t('예) 불고기 영상 1편(986초)에서 경계 탐지 77개 조건을 비교했다. '), t('tw_finch_level0', { bold: true, color: INK }), t('이 종합 0.941로 1위, 균등 추출 기준(0.926)과 차이 0.015.')]),
    p(ph('권고: 다음 실험 또는 채택할 방법')),
  ]),
  row('Reference', '참조 라벨 성격', [p([ph('사람 검수 consensus / 개인 라벨 / 모델·어시스턴트 참조'), t(' — 모델 참조면 "사람 정답 아님"을 명시', { size: 17, color: INK3 })])]),
  rule(),
  row('Question', '연구 질문', [p(ph('이 실험이 답하는 질문 한 문장'))]),
  row('Lineage', '이전 실험과의 연결', [
    itemHead('[이전 실험 이름]'), itemSub('[폴더 · 날짜]'), p(ph('이 실험에서 무엇을 이어받았나')),
  ]),
  rule(),
  row('Setup', '데이터와 설정', [
    itemHead('Model'), itemSub('gemini-3.8-flash · thinking medium'), p(ph('다르면 이유')),
    itemHead('Input video'), itemSub('[요리 · 길이 · 해상도 · OID 앞 12자리]'),
    itemHead('Sampling'), itemSub('[분석 FPS · 입력 폭 · 묶음 장수 · 조건당 호출 수]'),
  ]),
  row('Metrics', '평가 지표 · 팀 공통 정의', [dataTable(['지표', '정의', '방향'], [
    ['경계 F1 (±5초)', '정답 경계 5초 이내 적중, 정밀도·재현율 조화평균', '↑'],
    ['평균 구간 IoU', '겹친 길이 ÷ 합친 길이의 평균', '↑'],
    ['단계 누락률', '정답 단계 중 예측에 없는 비율', '↓'],
    ['종합 점수', '(F1 + IoU + (1 − 누락률)) ÷ 3', '↑'],
    ['입력 토큰 · 호출 수', '기록 없으면 "미기록"', '↓'],
  ], [2000, 4038, 700])]),
  new Paragraph({ children: [new PageBreak()] }),

  row('Results', '종합 점수 게이지 · 0.85~0.96', [gauges([
    ['tw_finch_level0', '0.941', (0.941 - 0.85) / 0.11, true],
    ['clip_two_window_5s', '0.931', (0.931 - 0.85) / 0.11],
    ['visual_change_peaks', '0.931', (0.931 - 0.85) / 0.11],
    ['uniform_input_w320_pack4', '0.928', (0.928 - 0.85) / 0.11],
    ['kmeans_temporal_tree', '0.926', (0.926 - 0.85) / 0.11],
    ['uniform_frames (기준)', '0.926', (0.926 - 0.85) / 0.11, true],
  ]), p(t('작성 예시: all_methods_20261013 실제 값. 진한 막대 = 1위와 기준선.', { size: 16, color: INK3 }), { spacing: { before: 100 } })]),
  rule(),
  row('Table', '조건별 결과', [dataTable(['#', '조건', 'F1', 'IoU', '종합', '토큰'], [
    ['1', 'tw_finch_level0', '0.857', '0.965', '0.941', '204,680'],
    ['7', 'uniform_frames (기준)', '0.857', '0.921', '0.926', '230,844'],
    ['[ ]', '[ ]', '[ ]', '[ ]', '[ ]', '[ ]'],
  ], [400, 2338, 900, 900, 900, 1300], [0, 2, 3, 4, 5]), cap('Table 1 · 종합 점수 내림차순')]),
  rule(),
  row('Figures', '그림', [
    img('fig_bar.png', 400, 215), cap('Figure 1 · 방법별 종합 점수 (bar_compare)'),
    img('fig_scatter.png', 400, 215), cap('Figure 2 · 비용 대비 정확도 (scatter_cost)'),
  ]),
  new Paragraph({ children: [new PageBreak()] }),

  row('Limits', '해석과 한계', [bullet(ph('영상 수 · 요리 종류 · 반복 횟수')), bullet(ph('차이가 의미 있는 크기인가')), bullet(ph('다음 단계'))]),
  rule(),
  row('Reproduce', '재현 정보', [dataTable(['항목', '값'], [
    ['코드 커밋', '[git rev-parse HEAD]'], ['실행 명령', '[python experiments/…/run.py]'], ['결과 위치', '[runs/<실행ID>/]'],
    ['라벨 해시', '[sha256 앞 12자리]'], ['비용', '[토큰 · 호출 수 — 없으면 "미기록"]'],
  ], [2000, 4738])]),
  rule(),
  row('Style', '작성 규칙 · 제출 전 삭제', [
    bullet(t('섹션명은 왼쪽 열에 한글 굵게, 그 위에 작은 영문 대문자. 본문은 오른쪽 열.')),
    bullet(t('본문 맑은 고딕 10.5pt, 섹션명 한글 12.5pt 굵게 + 영문 7.5pt, 제목 26pt. 숫자·경로는 Consolas.')),
    bullet(t('색은 회색 4단계만: #1F2123(강조) #3C4044(본문) #6A7075(보조) #E6E7E7(선).')),
    bullet(t('그래프: benchmark_style.py에서 primary=#2B2D2F, baseline=#A3A8AC로 그린다.')),
    bullet(t('구분선 끝의 □는 섹션 묶음이 끝나는 곳에만 둔다.')),
  ]),
];

const doc = new Document({
  creator: 'Robotable team', title: '벤치마크·방법론 보고서 양식 B (모노톤)',
  styles: { default: { document: { run: { font: FONT, size: 19, color: INK2 } } } },
  numbering: { config: [{ reference: 'sq', levels: [{ level: 0, format: LevelFormat.BULLET, text: '□', alignment: AlignmentType.LEFT,
    style: { paragraph: { indent: { left: 300, hanging: 240 } }, run: { color: INK3, size: 14 } } }] }] },
  sections: [{
    properties: { page: { margin: { top: 1300, bottom: 1100, left: 1134, right: 1134 } } },
    footers: { default: new Footer({ children: [p([
      new TextRun({ text: 'ROBOTABLE · BENCHMARK        ', font: FONT, size: 14, color: INK3, characterSpacing: 40 }),
      new TextRun({ children: [PageNumber.CURRENT], font: FONT, size: 14, color: INK3 }),
    ])] }) },
    children,
  }],
});

Packer.toBuffer(doc).then((buf) => {
  const out = process.argv[2] || path.join(__dirname, '벤치마크_방법론_보고서_양식_B2_모노톤_가독성.docx');
  fs.writeFileSync(out, buf);
  console.log(out);
});
