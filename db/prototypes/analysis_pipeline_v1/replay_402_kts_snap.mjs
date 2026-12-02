// 듬성 층을 「KTS 분당 2개를 작은 경계에 맞춰 붙이기」(kts_snap, 402 3판 서비스 제안)로 만든 경우를 402 실제 기록으로 확인한다.
// 기록: runs/dev10_v3_coarse의 kts_d2 후보(맥락 분석 a·b) + 그 작은 구간·라벨을 만든 runs/dev10_v2_bu.
// 402 coarse.py: 작은 구간·라벨은 dev10_v2_bu에서 그대로 가져오고, KTS 분당 2개 경계를 가장 가까운 작은 구간 시작에 맞춰
// 단계를 만든 뒤, 단계 이름은 Luna 없이 안에 든 '동사 대상'을 중복 없이 앞에서 4개까지 '; '로 잇는다. 루프는 돌리지 않는다.
//
// 사용(저장소 루트): node db/prototypes/analysis_pipeline_v1/replay_402_kts_snap.mjs <runs/dev10_v2_bu> <runs/dev10_v3_coarse>
// 모든 쓰기는 writes.mjs(쓰기 순서 계약)로만 한다. CHECK_PG_URL을 주면 실제 PostgreSQL에서 돈다.
import { readdirSync, existsSync } from 'node:fs';
import { join } from 'node:path';
import { S, sha, randomUUID, openDb, applySchema, newRequest, claim } from './lib.mjs';
import { pipelineWrites } from './writes.mjs';
import { MS, json, readCalls, ctxSteps, callInput, labelCalls } from './replay_lib.mjs';

const [buDir, v3Dir] = process.argv.slice(2);
if (!buDir || !v3Dir || !existsSync(buDir) || !existsSync(v3Dir)) {
  console.error('사용: node replay_402_kts_snap.mjs <runs/dev10_v2_bu 폴더> <runs/dev10_v3_coarse 폴더>');
  process.exit(2);
}
const db = await openDb();
await applySchema(db);
const q = (sql, p) => db.query(sql, p);

async function replayClip(clip) {
  const bu = json(join(buDir, clip, 'result.json')), v3 = json(join(v3Dir, clip, 'result.json'));
  const cfg = bu.cfg, n = bu.n;
  const diffs = [];
  const expect = (cond, what, got, want) => { if (!cond) diffs.push(`${what}: 기록 ${JSON.stringify(want)} / DB ${JSON.stringify(got)}`); };
  const buCalls = readCalls(join(buDir, clip)), v3Calls = readCalls(join(v3Dir, clip));
  const [ca, cb] = ['a', 'b'].map((p) => v3Calls.find((c) => c.kind === 'context' && c.tag === `kts_d2${p}`));

  const R = await newRequest(db, 'kts-snap-' + clip);
  const attemptId = await claim(db, R.req, 'replay-worker');
  const W = pipelineWrites(db, { attemptId, epoch: 1, workerId: 'replay-worker' });
  const run = randomUUID();
  const segIds = new Map();
  const ctx = { lastLabelCall: null, segOf: (s, e) => segIds.get(`${s}-${e}`) };

  // 루프 없음(max_rounds 0): 0회차 맥락 분석이 짚은 문제는 고치지 않고 사람 확인으로 넘긴다.
  await W.startRun({ id: run, request_id: R.req, input_id: R.input, input_sha256: R.inputSha, duration_ms: n * MS, pipeline_version: '402-coarse-kts_snap',
    record_mode: 'test', config_json: { ...cfg, coarse: 'kts_snap', source: `S15P31E109-402 runs/dev10_v3_coarse/${clip}` }, config_sha256: sha('kts_snap|' + JSON.stringify(cfg)),
    min_len_ms: cfg.min_len * MS, max_resplit_steps: cfg.max_steps, max_rounds: 0 });
  await W.startStage(run, 'embed');
  await W.completeEmbedding(run, { key: `experiments/boundary_detection/20261103_S15P31E109-400_ai100_egemma/emb/${clip}.npy`, rows: n, spec: sha('google/embeddinggemma-2@f9972ac2|1fps|280tok|fp32') });
  await W.startStage(run, 'segment');
  const v1 = await W.commitSegments(run, { key: `${clip}/kts_fine_d${cfg.fine_d}.json`, spec: sha(`kts|d${cfg.fine_d}|min${cfg.min_len}`) }, [0, ...bu.base, n].map((x) => x * MS));
  for (const x of v1.segs) segIds.set(`${x.s}-${x.e}`, x.segId);
  await W.startStage(run, 'label');
  const labels = await labelCalls(W, run, clip, buCalls.filter((c) => c.kind === 'label' && c.tag === 'base'), 0, ctx, (t, L, id) => W.bindSet(t, v1.setId, ctx.segOf(L.s, L.e), id));
  await W.finishStage(run, 'label');

  // 단계: v3 맥락 분석 프롬프트의 단계 목록 그대로, 출처 kts_snap, 이름 호출 없음
  await W.startStage(run, 'group');
  const steps = ctxSteps(ca).map((st) => ({ ...st, first: v1.segs.findIndex((x) => x.s === st.s), last: v1.segs.findIndex((x) => x.e === st.e), source: 'kts_snap', callId: null }));
  await W.sealSet(run, v1.setId, steps, { finishGroupStage: true, coarseKts: { key: `${clip}/kts_coarse_d${cfg.coarse_d}.json`, spec: sha(`kts|d${cfg.coarse_d}|min${cfg.min_len}`) } });

  // 맥락 분석 0회차 a·b
  await W.startStage(run, 'context');
  const round = await W.openRound(run, 0, v1.setId);
  const valid = (ans) => (Array.isArray(ans?.problems) ? ans.problems : []).filter((p) => p && typeof p === 'object' && ['missing', 'mixed', 'redundant', 'order'].includes(p.type))
    .map((p) => ({ type: p.type, stepIdx: p.ids.map((x) => Number(x) - 1), why: String(p.why ?? '') }));
  const ioA = callInput(clip, ca, 'context', 0, 'a'), ioB = callInput(clip, cb, 'context', 0, 'b');
  const a = (await W.beginCall(run, ioA.begin)).id;
  await W.endCall(run, a, ioA.end(), (t) => W.writeProblems(t, round, 'a', valid(ca.answer)));
  const b = (await W.beginCall(run, ioB.begin)).id;
  await W.endCall(run, b, ioB.end(), async (t) => { await W.writeProblems(t, round, 'b', valid(cb.answer)); await W.attachRoundCalls(t, round, a, b); });
  const probs = (await q(`SELECT id, type, step_idx, why, start_ms, end_ms FROM ${S}.problem_agreed WHERE round_id=$1 ORDER BY ord`, [round])).rows;
  if (!probs.length) {
    await W.commitRound(run, round, { state: 'passed' });
    await W.finishRun(run, 'succeeded', v1.setId);
  } else {
    await W.commitRound(run, round, { state: 'stopped', stopReason: 'max_rounds',
      reviews: probs.map((p) => ({ problem_id: p.id, start_ms: p.start_ms, end_ms: p.end_ms, reason: 'max_rounds', why: `${p.type}: ${p.why}` })) });
    await W.finishRun(run, 'needs_review', v1.setId);
  }

  // ---- 맞춰 보기
  // (1) 단계 경계 = kts_d2 경계를 가장 가까운 작은 구간 시작에 맞춘 것(coarse.py near)
  const starts = v1.segs.map((x) => x.s / MS);
  const near = [...new Set(v3.kts_d2.map((t) => { let best = 1; for (let i = 1; i < starts.length; i++) if (Math.abs(starts[i] - t) < Math.abs(starts[best] - t)) best = i; return best; }))].sort((x, y) => x - y);
  const stepRows = (await q(`SELECT start_s, end_s, label, label_source FROM ${S}.label_draft WHERE pipeline_run_id=$1 AND layer='step' ORDER BY idx`, [run])).rows;
  expect(JSON.stringify(stepRows.slice(1).map((x) => Number(x.start_s))) === JSON.stringify(near.map((i) => starts[i])), '단계 경계 = kts_d2를 작은 경계에 맞춘 것', stepRows.length, near.length + 1);
  expect(stepRows.every((x) => x.label_source === 'kts_snap'), '단계 출처 kts_snap', stepRows.map((x) => x.label_source), 'kts_snap');
  // (2) 단계 이름 = DB에 든 라벨로 다시 만든 이름(동사 대상, 중복 없이 앞 4개)
  const fine = (await q(`SELECT start_s, end_s, label FROM ${S}.label_draft WHERE pipeline_run_id=$1 AND layer='fine' ORDER BY idx`, [run])).rows;
  const rebuilt = stepRows.map((st) => {
    const lab = [];
    for (const f of fine) if (Number(f.start_s) >= Number(st.start_s) && Number(f.end_s) <= Number(st.end_s)) { const t = (f.label ?? '').trim(); if (t && !lab.includes(t)) lab.push(t); }
    return lab.slice(0, 4).join('; ');
  });
  expect(JSON.stringify(rebuilt) === JSON.stringify(stepRows.map((x) => x.label)), '단계 이름 = DB 라벨로 다시 만든 이름', rebuilt.filter((x, i) => x !== stepRows[i].label).slice(0, 2), stepRows.filter((x, i) => x.label !== rebuilt[i]).slice(0, 2).map((x) => x.label));
  // (3) 두 번 다 짚은 문제 = 402 result.json ctx.kts_d2.problems
  const want = v3.ctx.kts_d2.problems.map((p) => [p.type, p.ids]);
  const got = probs.map((p) => [p.type, (Array.isArray(p.step_idx) ? p.step_idx : String(p.step_idx).replace(/[{}]/g, '').split(',')).map((x) => Number(x) + 1)]);
  expect(JSON.stringify(got) === JSON.stringify(want), '두 번 다 짚은 문제', got, want);
  const pr = (await q(`SELECT state, current_stage, open_reviews, steps FROM ${S}.run_progress WHERE pipeline_run_id=$1`, [run])).rows[0];
  return { clip, steps: stepRows.length, problems: probs.length, labels: labels.size, ...pr, diffs };
}

let failed = 0;
const clips = readdirSync(v3Dir).filter((x) => existsSync(join(v3Dir, x, 'result.json')) && existsSync(join(buDir, x, 'result.json'))).sort();
for (const clip of clips) {
  try {
    const r = await replayClip(clip);
    if (r.diffs.length) failed++;
    console.log(`${r.diffs.length ? 'FAIL' : 'PASS'} ${clip} · 작은 구간 ${r.labels} · kts_snap 단계 ${r.steps} · 두 번 다 짚은 문제 ${r.problems} · 사람 확인 ${r.open_reviews} · ${r.state}`);
    for (const d of r.diffs) console.log('   -', d);
  } catch (e) {
    failed++;
    console.log(`FAIL ${clip} · DB가 거절 -> ${e.message.split('\n')[0]}${e.where ? ' @ ' + e.where.split('\n')[0] : ''}`);
  }
}
console.log(`\n${clips.length - failed}/${clips.length} 클립 일치(kts_snap) · PostgreSQL ${(await q('SHOW server_version')).rows[0].server_version}`);
process.exit(failed ? 1 : 0);
