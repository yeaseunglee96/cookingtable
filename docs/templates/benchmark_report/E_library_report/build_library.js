// experiments/index.csv → library.html. 저장소 루트에서: node docs/templates/benchmark_report/E_library_report/build_library.js
const fs = require('fs');
const path = require('path');
const here = __dirname;
const [csvPath, tplPath, outPath] = [
  process.argv[2] || path.join(here, '../../../../experiments/index.csv'),
  process.argv[3] || path.join(here, 'library_template.html'),
  process.argv[4] || path.join(here, 'library.html'),
];

function parseCSV(text) {
  const rows = []; let row = [], cell = '', q = false;
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (q) { if (c === '"' && text[i + 1] === '"') { cell += '"'; i++; } else if (c === '"') q = false; else cell += c; }
    else if (c === '"') q = true;
    else if (c === ',') { row.push(cell); cell = ''; }
    else if (c === '\n') { row.push(cell); rows.push(row); row = []; cell = ''; }
    else if (c !== '\r') cell += c;
  }
  if (cell || row.length) { row.push(cell); rows.push(row); }
  return rows;
}

const [head, ...body] = parseCSV(fs.readFileSync(csvPath, 'utf8').replace(/^﻿/, '')).filter(r => r.length > 1);

const STAGE = { boundary_detection: 'S1', frame_sampling: 'S2', image_packing: 'S3', review_loop: 'S3-S4', preprocessing: 'PRE', archive: 'ARC', research: 'SUP', docs: 'SUP', db: 'SUP' };
// reference_status → 정답 등급. 모르는 값은 D로 숨기지 않고 '?'(미분류)로 표시하고 실행할 때 경고한다.
const GRADE = {
  human_and_human_reviewed_ai_export_flags: 'C',
  luna_and_mr_refs_not_human_gt_plus_risotto_personal_human_labels: 'D+B',
  human_reviewed_personal: 'B',
  user_assumed_gt_human_reviewed_personal: 'B',
  individual_reviewed_flags_personal_not_consensus_development_exposed: 'B',
  company_spreadsheet_answers_authoring_unrecorded: 'R',
  assistant_or_model_draft_not_human_gt: 'D',
  model_proposals_not_human_gt: 'D',
  model_proposals_without_human_adoption: 'D',
  development_examples_not_human_gt: 'D',
  model_agreement_not_accuracy: 'D',
  codex_visual_draft_not_human_gt: 'D',
  legacy_provisional_segment_labels_not_release_frame_gold: 'D',
  provisional_codex_and_unattributed_not_consensus: 'D',
  approximate_user_and_screen_read_not_consensus: 'D',
  not_applicable: '-',
};
const STATUS = {
  completed: '완료', recorded_result: '결과 기록', completed_with_invalid_outputs: '완료 · 무효 출력 보존',
  code_only: '코드만', blocked_at_model_backend: '중단 · 백엔드 실패', partial_pilot: '부분 시험',
  reference_draft: '참조 초안', legacy_code: '레거시 코드', support_record: '지원 기록',
};
const REF = {
  assistant_or_model_draft_not_human_gt: '어시스턴트·모델 참조, 사람 정답 아님',
  model_proposals_not_human_gt: '모델 제안 참조, 사람 정답 아님',
  model_proposals_without_human_adoption: '모델 제안, 사람 채택 없음',
  development_examples_not_human_gt: '개발용 예시, 사람 정답 아님',
  model_agreement_not_accuracy: '모델 간 일치도, 정확도 아님',
  codex_visual_draft_not_human_gt: 'Codex 시각 초안, 사람 정답 아님',
  human_and_human_reviewed_ai_export_flags: '사람 라벨 + 사람 검수 AI 라벨',
  luna_and_mr_refs_not_human_gt_plus_risotto_personal_human_labels: '모델·팀원 행동표 참조 + 리조또 사람 개인 라벨',
  human_reviewed_personal: '개인 사람 검수 라벨, 팀 합의 아님',
  user_assumed_gt_human_reviewed_personal: '개인 사람 검수 라벨을 정답으로 사용, 팀 합의 아님',
  individual_reviewed_flags_personal_not_consensus_development_exposed: '개인 사람 검수 라벨, 팀 합의 아님, 개발 노출',
  company_spreadsheet_answers_authoring_unrecorded: '회사 제공 정답 스프레드시트, 작성·검수 절차 미기록',
  legacy_provisional_segment_labels_not_release_frame_gold: '과거 잠정 구간 라벨, 최종 정답 아님',
  provisional_codex_and_unattributed_not_consensus: 'Codex 잠정·작성자 미상 라벨, 합의 아님',
  approximate_user_and_screen_read_not_consensus: '사용자 대략 표시와 화면 판독, 합의 아님',
  not_applicable: '정답 비교 없음',
};

const recs = body.map(r => {
  const o = Object.fromEntries(head.map((h, i) => [h, r[i] || '']));
  const m = (o.id + ' ' + o.path).match(/(20\d{6})/);
  const jira = ((o.id + ' ' + o.notes).match(/S15P31E109-\d+/) || [''])[0];
  return {
    id: o.id, kind: o.kind, family: o.family, path: o.path, title: o.title,
    stage: STAGE[o.family] || 'SUP',
    status: o.status, statusKo: STATUS[o.status] || o.status,
    grade: GRADE[o.reference_status] || (console.warn('미분류 reference_status:', o.id, o.reference_status), '?'),
    ref: REF[o.reference_status] || o.reference_status,
    report: o.report_path, deps: o.depends_on ? o.depends_on.split(';') : [], notes: o.notes,
    date: m ? `${m[1].slice(0, 4)}-${m[1].slice(4, 6)}-${m[1].slice(6, 8)}` : '',
    jira,
  };
});

const tpl = fs.readFileSync(tplPath, 'utf8');
const htmlHead = `<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
</head>
<body>
`;
const d = new Date(), built = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
fs.writeFileSync(outPath, htmlHead + tpl.replace('/*__DATA__*/[]', JSON.stringify(recs)).replaceAll('__BUILD_DATE__', built).replaceAll('__ROWS__', String(recs.length)).trim() + '\n</body>\n</html>\n');
console.log(recs.length, 'records;', recs.filter(r => r.kind === 'experiment').length, 'experiments');
console.log(Object.entries(recs.reduce((a, r) => (a[r.grade] = (a[r.grade] || 0) + 1, a), {})));
console.log(Object.entries(recs.reduce((a, r) => (a[r.stage] = (a[r.stage] || 0) + 1, a), {})));
