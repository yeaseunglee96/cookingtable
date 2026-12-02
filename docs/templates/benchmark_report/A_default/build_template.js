// Builds the shared benchmark/methodology report template (.docx).
const fs = require('fs');
const path = require('path');
const {
  Document, Packer, Paragraph, TextRun, HeadingLevel, AlignmentType, Table, TableRow, TableCell,
  WidthType, ShadingType, BorderStyle, ImageRun, PageBreak, Footer, Header, PageNumber,
  TableOfContents, LevelFormat,
} = require('docx');

const FONT = 'Malgun Gothic';
const MONO = 'Consolas';
const PRIMARY = '08715B';
const INK = '242B2F';
const MUTED = '6B767C';
const LINE = 'D9E1E4';
const FILL = 'EEF4F1';
const W = 9026; // A4 text width in DXA with 2.54cm margins

const t = (text, o = {}) => new TextRun({ text, font: o.mono ? MONO : FONT, ...o });
const ph = (text) => new TextRun({ text: `[${text}]`, font: FONT, italics: true, color: MUTED });
const p = (children, o = {}) => new Paragraph({ children: [].concat(children), ...o });
const h1 = (text) => new Paragraph({ heading: HeadingLevel.HEADING_1, children: [t(text)] });
const h2 = (text) => new Paragraph({ heading: HeadingLevel.HEADING_2, children: [t(text)] });
const bullet = (children) => new Paragraph({ numbering: { reference: 'bullets', level: 0 }, children: [].concat(children) });
const caption = (text) => new Paragraph({ style: 'Caption', children: [t(text)] });
const note = (text) => new Paragraph({ style: 'Guide', children: [t(text)] });

const border = { style: BorderStyle.SINGLE, size: 4, color: LINE };
const borders = { top: border, bottom: border, left: border, right: border };
function table(headers, rows, widths) {
  const cell = (content, head, w) => new TableCell({
    width: { size: w, type: WidthType.DXA }, borders,
    shading: head ? { type: ShadingType.CLEAR, fill: FILL, color: 'auto' } : undefined,
    margins: { top: 60, bottom: 60, left: 100, right: 100 },
    children: [p(typeof content === 'string' ? (content.startsWith('[') ? ph(content.slice(1, -1)) : t(content, { bold: head, size: 18 })) : content)],
  });
  return new Table({
    width: { size: W, type: WidthType.DXA }, columnWidths: widths,
    rows: [
      new TableRow({ tableHeader: true, children: headers.map((h, i) => cell(h, true, widths[i])) }),
      ...rows.map((r) => new TableRow({ children: r.map((c, i) => cell(c, false, widths[i])) })),
    ],
  });
}
function figure(file, widthPx, heightPx) {
  return p(new ImageRun({ type: 'png', data: fs.readFileSync(path.join(__dirname, 'figures', file)), transformation: { width: widthPx, height: heightPx } }), { alignment: AlignmentType.CENTER });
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

const cover = [
  p(t('ROBOTABLE · S15P31E109', { color: PRIMARY, bold: true, size: 20 }), { spacing: { before: 2400 } }),
  p(t('[실험/방법론 제목]', { bold: true, size: 44, color: INK }), { spacing: { before: 200, after: 120 } }),
  p(t('벤치마크 · 방법론 보고서', { size: 24, color: MUTED }), { spacing: { after: 600 } }),
  table(['항목', '내용'], [
    ['문서 종류', '[벤치마크 보고서 / 방법론 정리 중 하나]'],
    ['Jira 키', '[S15P31E109-00]'],
    ['작성자', '[이름 — 실제 작성자만 기입]'],
    ['작성일 / 버전', '[YYYY-MM-DD / v1.0]'],
    ['상태', '[초안 / 검토 중 / 확정]'],
    ['참조 라벨 성격', '[사람 검수 consensus / 개인 라벨 / 모델·어시스턴트 참조(사람 정답 아님)]'],
    ['실험 폴더', '[experiments/<주제>/YYYYMMDD_JIRA키_실험명/]'],
  ], [2400, W - 2400]),
  p(new PageBreak()),
];

const guide = [
  h1('작성 규칙 (제출 전 이 페이지 삭제)'),
  note('이 페이지는 팀 공통 규칙입니다. 양식의 회색 기울임 [대괄호] 문구를 지우고 실제 내용을 채웁니다.'),
  h2('문서 정리 기준'),
  bullet([t('한 문서는 한 연구 질문만 다룹니다. 다른 질문이면 새 문서와 새 실험 폴더를 만듭니다.')]),
  bullet([t('결론을 먼저 씁니다. 1장 요약만 읽어도 결과와 한계를 알 수 있어야 합니다.')]),
  bullet([t('효과가 없던 실험도 같은 양식으로 남깁니다.')]),
  bullet([t('AI·어시스턴트가 만든 참조 라벨은 "사람 정답"이라고 쓰지 않습니다. 표지의 참조 라벨 성격을 반드시 채웁니다.')]),
  bullet([t('모델 설정은 gemini-3.8-flash, thinking medium이 기본입니다. 다르면 이유를 3장에 씁니다.')]),
  bullet([t('파일명: '), t('YYYYMMDD_JIRA키_제목.docx', { mono: true }), t('. 저장 위치: 실험 폴더의 '), t('report/', { mono: true }), t('.')]),
  h2('글꼴과 서식'),
  table(['요소', '글꼴', '크기', '비고'], [
    ['본문', '맑은 고딕', '10pt', '줄 간격 1.3'],
    ['제목 1 / 2 / 3', '맑은 고딕 굵게', '16 / 13 / 11pt', '제목 1은 진녹색 #08715B'],
    ['표 내용', '맑은 고딕', '9pt', '머리글 행 연녹색 #EEF4F1, 숫자 오른쪽 정렬'],
    ['캡션', '맑은 고딕', '9pt', '표는 위, 그림은 아래. "표 1." "그림 1."'],
    ['코드·경로·명령', 'Consolas', '9pt', '파일 경로, 실행 명령, 모델 ID'],
  ], [2000, 2300, 1700, W - 6000]),
  h2('그래프 규칙'),
  bullet([t('모든 그래프는 '), t('tools/reports/benchmark_style.py', { mono: true }), t('로 그립니다. 직접 색이나 폰트를 지정하지 않습니다.')]),
  bullet([t('목적별 그래프 종류를 고정합니다:')]),
  table(['보여줄 것', '그래프', '함수'], [
    ['방법 간 점수 비교', '가로 막대 (높은 점수가 위)', 'bar_compare'],
    ['설정 변화(FPS·해상도·장수)에 따른 변화', '선 그래프 + 점', 'line_trend'],
    ['비용 대비 정확도', '산점도 (왼쪽 위가 좋음)', 'scatter_cost'],
  ], [3600, 3000, W - 6600]),
  bullet([t('강조할 방법(제안 방법, 최고점)은 진녹색, 나머지와 기준선은 회색입니다.')]),
  bullet([t('그래프 안에는 제목을 넣지 않고, Word 캡션으로 번호와 제목을 붙입니다.')]),
  bullet([t('축 이름에 단위와 방향을 씁니다. 예: "경계 F1 (±5초)", "입력 토큰 (천 개)", "종합 점수 (0–1, 높을수록 좋음)".')]),
  bullet([t('PNG는 Word용, SVG는 HTML 보고서용으로 함께 저장됩니다(save 함수).')]),
  p(new PageBreak()),
];

const body = [
  new TableOfContents('목차', { hyperlink: true, headingStyleRange: '1-2' }),
  p(new PageBreak()),

  h1('1. 요약'),
  note('3~5줄. 질문, 핵심 결과(숫자 포함), 권고, 한계 순서.'),
  bullet(ph('질문: 무엇을 비교했는가')),
  bullet(ph('결과: 예) 77개 조건 중 tw_finch_level0이 종합 0.941로 1위, 균등 추출 기준(0.926)과 차이 0.015')),
  bullet(ph('권고: 다음 실험 또는 채택할 방법')),
  bullet(ph('한계: 예) 영상 1편, 모델 참조 라벨 기준')),

  h1('2. 목적과 연구 질문'),
  p(ph('이 실험이 답하려는 질문 한 문장과 배경. 이전 실험과의 연결(depends_on)을 적습니다.')),

  h1('3. 데이터와 실험 설정'),
  h2('3.1 입력 영상'),
  caption('표 1. 입력 영상'),
  table(['영상 (폴더 이름)', 'OID 앞 12자리', '길이', '해상도', '참조 라벨 파일'], [
    ['[볶음밥_720p_04m21s_…]', '[96ffb03004b1]', '[4:21]', '[1280×720]', '[labels_작성자.csv]'],
    ['[ ]', '[ ]', '[ ]', '[ ]', '[ ]'],
  ], [2600, 1600, 1000, 1400, W - 6600]),
  h2('3.2 모델과 처리 설정'),
  caption('표 2. 공통 설정'),
  table(['항목', '값'], [
    ['모델 / thinking', '[gemini-3.8-flash / medium]'],
    ['분석 FPS', '[예: 1fps]'],
    ['입력 해상도 / 묶음', '[예: 폭 320px, 4장 묶음]'],
    ['프롬프트 버전', '[예: recipe-stage-events-v1]'],
    ['반복 횟수', '[예: 조건당 1회]'],
  ], [3000, W - 3000]),

  h1('4. 비교 방법'),
  note('조건마다 한 줄. 기준(baseline)을 반드시 포함합니다.'),
  caption('표 3. 비교 조건'),
  table(['조건 ID', '계열', '설명 (한 문장)', '기준 여부'], [
    ['[uniform_frames]', '[baseline]', '[일정 간격으로 프레임 추출]', '[예]'],
    ['[tw_finch_level0]', '[temporal_structure]', '[유사 장면을 시간 순서로 묶음]', '[아니오]'],
  ], [2400, 2000, 3400, W - 7800]),

  h1('5. 평가 지표'),
  note('아래 정의는 팀 공통입니다. 바꾸거나 추가하면 이 표에 이유와 함께 적습니다.'),
  caption('표 4. 평가 지표'),
  table(['지표', '정의', '좋은 방향'], [
    ['경계 F1 (±5초)', '예측 경계가 정답 경계 5초 이내면 적중. 정밀도와 재현율의 조화평균', '높을수록'],
    ['평균 구간 IoU', '정답 구간과 예측 구간의 겹친 길이 ÷ 합친 길이의 평균', '높을수록'],
    ['단계 누락률', '정답 단계 중 예측에 없는 비율', '낮을수록'],
    ['종합 점수', '(F1 + IoU + (1 − 누락률)) ÷ 3', '높을수록'],
    ['입력 토큰 / 호출 수', '모델에 보낸 토큰 합계와 API 호출 횟수', '낮을수록'],
  ], [2300, 5200, W - 7500]),

  h1('6. 결과'),
  h2('6.1 종합 결과'),
  caption('표 5. 조건별 결과 (종합 점수 내림차순)'),
  table(['순위', '조건', '경계 F1', 'IoU', '누락률', '종합', '입력 토큰'], [
    ['1', 'tw_finch_level0', '0.857', '0.965', '0.000', '0.941', '204,680'],
    ['7', 'uniform_frames (기준)', '0.857', '0.921', '0.000', '0.926', '230,844'],
    ['[ ]', '[ ]', '[ ]', '[ ]', '[ ]', '[ ]', '[ ]'],
  ], [800, 2626, 1000, 1000, 1000, 1000, 1600]),
  note('위 두 행은 77조건 비교(all_methods_20261013)의 실제 값으로 넣은 작성 예시입니다.'),
  h2('6.2 그래프'),
  figure('fig_bar.png', 600, 340),
  caption('그림 1. 방법별 종합 점수 상위 10개 (bar_compare 예시)'),
  figure('fig_scatter.png', 600, 340),
  caption('그림 2. 입력 토큰 대비 종합 점수 (scatter_cost 예시)'),
  figure('fig_line.png', 600, 340),
  caption('그림 3. 분석 FPS에 따른 경계 F1 (line_trend 예시, 가상 데이터)'),

  h1('7. 해석과 한계'),
  bullet(ph('결과가 의미하는 것: 숫자 차이가 실제로 의미 있는 차이인가')),
  bullet(ph('한계: 영상 수, 요리 종류, 참조 라벨 성격, 반복 횟수')),
  bullet(ph('다음 단계: 이어서 할 실험 또는 채택 여부')),

  h1('8. 재현 정보'),
  caption('표 6. 재현 정보'),
  table(['항목', '값'], [
    ['코드 커밋', '[git rev-parse HEAD 결과]'],
    ['실행 명령', '[python experiments/…/run.py --config config.yaml]'],
    ['설정 파일', '[config.yaml 경로]'],
    ['결과 위치', '[runs/<실행ID>/]'],
    ['라벨 파일 해시', '[sha256 앞 12자리]'],
    ['비용', '[입력/출력 토큰, 호출 수 — 기록이 없으면 "미기록", 0으로 쓰지 않음]'],
  ], [2600, W - 2600]),

  h1('부록. 용어'),
  table(['용어', '뜻'], [
    ['프레임 / FPS', '영상 속 사진 한 장 / 1초당 사진 수'],
    ['경계', '조리 단계가 바뀌는 시점'],
    ['참조 라벨', '점수 계산의 기준으로 쓴 라벨. 사람 검수 여부를 반드시 표기'],
    ['[ ]', '[ ]'],
  ], [2600, W - 2600]),
];

const doc = new Document({
  creator: 'Robotable team', title: '벤치마크·방법론 보고서 양식',
  styles: {
    default: { document: { run: { font: FONT, size: 20, color: INK }, paragraph: { spacing: { line: 312, after: 100 } } } },
    paragraphStyles: [
      { id: 'Heading1', name: 'Heading 1', basedOn: 'Normal', next: 'Normal', quickFormat: true,
        run: { font: FONT, size: 32, bold: true, color: PRIMARY }, paragraph: { spacing: { before: 360, after: 160 }, outlineLevel: 0,
        border: { bottom: { style: BorderStyle.SINGLE, size: 6, color: LINE, space: 4 } } } },
      { id: 'Heading2', name: 'Heading 2', basedOn: 'Normal', next: 'Normal', quickFormat: true,
        run: { font: FONT, size: 26, bold: true, color: INK }, paragraph: { spacing: { before: 240, after: 120 }, outlineLevel: 1 } },
      { id: 'Heading3', name: 'Heading 3', basedOn: 'Normal', next: 'Normal', quickFormat: true,
        run: { font: FONT, size: 22, bold: true, color: INK }, paragraph: { spacing: { before: 200, after: 80 }, outlineLevel: 2 } },
      { id: 'Caption', name: 'Caption', basedOn: 'Normal', next: 'Normal', quickFormat: true,
        run: { font: FONT, size: 18, bold: true, color: INK }, paragraph: { spacing: { before: 120, after: 120 }, alignment: AlignmentType.CENTER } },
      { id: 'Guide', name: 'Guide', basedOn: 'Normal', next: 'Normal', quickFormat: true,
        run: { font: FONT, size: 18, italics: true, color: MUTED }, paragraph: { spacing: { after: 120 } } },
    ],
  },
  numbering: { config: [{ reference: 'bullets', levels: [{ level: 0, format: LevelFormat.BULLET, text: '•', alignment: AlignmentType.LEFT,
    style: { paragraph: { indent: { left: 400, hanging: 260 } } } }] }] },
  features: { updateFields: true },
  sections: [{
    properties: { page: { margin: { top: 1440, bottom: 1440, left: 1440, right: 1440 } } },
    headers: { default: new Header({ children: [p(t('로보터블 · 벤치마크·방법론 보고서', { size: 16, color: MUTED }), { alignment: AlignmentType.RIGHT })] }) },
    footers: { default: new Footer({ children: [p([t('', { size: 16 }), new TextRun({ children: [PageNumber.CURRENT], font: FONT, size: 16, color: MUTED })], { alignment: AlignmentType.CENTER })] }) },
    children: [...cover, ...guide, ...body],
  }],
});

Packer.toBuffer(doc).then((buf) => {
  const out = process.argv[2] || path.join(__dirname, '벤치마크_방법론_보고서_양식.docx');
  fs.writeFileSync(out, buf);
  console.log(out);
});
