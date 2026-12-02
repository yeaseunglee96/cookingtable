// S15P31E109-402 「아래에서 위로」 실제 실행 기록(runs/dev10_v2_bu, 10클립)을 v1.3 스키마에 그대로 넣어 보고,
// DB에 쌓인 결과가 402의 result.json과 같은지 확인한다. 모델 호출은 하지 않는다(기록된 프롬프트·답·영수증만 읽음).
// 모든 쓰기는 쓰기 순서 계약(WRITE_CONTRACT.md)의 참조 구현 writes.mjs로만 한다(메서드 하나 = fence가 붙은 트랜잭션 하나).
//
// 사용(저장소 루트):
//   git archive origin/exp/S15P31E109-402-feedback-loop experiments/boundary_detection/20261103_S15P31E109-402_feedback_loop/runs/dev10_v2_bu \
//     | tar -x -C <저장소 밖 폴더>
//   node db/prototypes/analysis_pipeline_v1/replay_402.mjs <저장소 밖 폴더>/experiments/.../runs/dev10_v2_bu
// CHECK_PG_URL을 주면 실제 PostgreSQL에서 돈다(README 「확인 결과」).
//
// 루프의 결정 규칙은 402 loop2.py(run_bu, stable_ctx, step_down, group)와 loop.py(label, same)를 따른다.
// 기록에서 읽을 수 없는 것: 임베딩 파일 실제 해시(LFS)·KTS 원 결과는 경로만 적고 해시는 자리 표시로 둔다.
import { readdirSync, existsSync } from 'node:fs';
import { join } from 'node:path';
import { S, sha, randomUUID, openDb, applySchema, newRequest, claim } from './lib.mjs';
import { pipelineWrites } from './writes.mjs';
import { MS, json, readCalls, ctxSteps, groupLines, layoutOf, callInput, labelCalls } from './replay_lib.mjs';

const runsDir = process.argv[2];
if (!runsDir || !existsSync(runsDir)) {
  console.error('사용: node replay_402.mjs <runs/dev10_v2_bu 폴더>');
  process.exit(2);
}
const db = await openDb();
await applySchema(db);
const q = (sql, p) => db.query(sql, p);

async function replayClip(clip) {
  const dir = join(runsDir, clip);
  const res = json(join(dir, 'result.json'));
  const cfg = res.cfg, n = res.n, minLen = cfg.min_len * MS;
  const diffs = [];
  const expect = (cond, what, got, want) => { if (!cond) diffs.push(`${what}: 기록 ${JSON.stringify(want)} / DB ${JSON.stringify(got)}`); };
  const calls = readCalls(dir);
  const byTag = (kind, tag) => calls.filter((c) => c.kind === kind && c.tag === tag);

  // ---- 요청·claim(Requests.java와 같은 조건) -> 이 attempt로만 쓴다
  const R = await newRequest(db, 'replay-' + clip);
  const attemptId = await claim(db, R.req, 'replay-worker');
  const W = pipelineWrites(db, { attemptId, epoch: 1, workerId: 'replay-worker' });
  const run = randomUUID();
  const segIds = new Map();
  const ctx = { lastLabelCall: null, segOf: (s, e) => segIds.get(`${s}-${e}`) };
  const remember = (segs) => { for (const x of segs) segIds.set(`${x.s}-${x.e}`, x.segId); };
  const callIds = new Map();
  async function plainCall(c, purpose, round, pass, contextFrom, apply) {
    const io = callInput(clip, c, purpose, round, pass, contextFrom);
    const { id } = await W.beginCall(run, io.begin);
    await W.endCall(run, id, io.end(), apply);
    callIds.set(c.name, id);
    return id;
  }

  // W1~W4: 실행 만들기 -> 임베딩 -> 작은 구간
  await W.startRun({ id: run, request_id: R.req, input_id: R.input, input_sha256: R.inputSha, duration_ms: n * MS, pipeline_version: '402-loop2-bu',
    record_mode: 'test', config_json: { ...cfg, source: `S15P31E109-402 runs/dev10_v2_bu/${clip}` }, config_sha256: sha(JSON.stringify(cfg)),
    min_len_ms: minLen, max_resplit_steps: cfg.max_steps, max_rounds: cfg.max_rounds });
  await W.startStage(run, 'embed');
  await W.completeEmbedding(run, { key: `experiments/boundary_detection/20261103_S15P31E109-400_ai100_egemma/emb/${clip}.npy`, rows: n,
    spec: sha('google/embeddinggemma-2@f9972ac2|1fps|280tok|fp32') });
  await W.startStage(run, 'segment');
  const v1 = await W.commitSegments(run, { key: `${clip}/kts_fine_d${cfg.fine_d}.json`, spec: sha(`kts|d${cfg.fine_d}|min${cfg.min_len}`) },
    [0, ...res.base, n].map((x) => x * MS));
  remember(v1.segs);

  // label: 라벨 호출마다 W5 -> W6(라벨 행 + 세트 v1이 쓰는 라벨)
  await W.startStage(run, 'label');
  const base = await labelCalls(W, run, clip, byTag('label', 'base'), 0, ctx, (t, L, labelId) => W.bindSet(t, v1.setId, ctx.segOf(L.s, L.e), labelId));
  for (const [i, x] of v1.segs.entries()) {
    const L = base.get(i + 1);
    expect(L && L.s === x.s && L.e === x.e, `v1 구간 ${i + 1} 라벨 범위`, L && [L.s, L.e], [x.s, x.e]);
    Object.assign(x, { labelId: L?.labelId, verb: L?.verb, object: L?.object });
  }
  await W.finishStage(run, 'label');

  // group: 묶기 호출(앞 묶음의 마지막 단계 이름을 넘김) -> W8 단계 + 봉인 + group 완료
  await W.startStage(run, 'group');
  const groupCalls = [];
  let prevGroup = null;
  for (const c of byTag('group', 'base')) { prevGroup = await plainCall(c, 'group', 0, null, prevGroup); groupCalls.push({ c, id: prevGroup }); }
  const nameCall = (st, prevSteps, roundGroups) => {
    const same = prevSteps.find((p) => p.s === st.s && p.e === st.e && p.name === st.name);
    if (same) return same.callId;
    const g = roundGroups.find(({ c }) => { const L = groupLines(c); return L.some((x) => x.s === st.s) && L.some((x) => x.e === st.e); });
    if (g) return g.id;
    return prevSteps.find((p) => p.s === st.s && p.name === st.name)?.callId ?? null;   // 이웃 단계를 합친 경우: 앞 단계 이름을 그대로 쓴다
  };
  const placeSteps = (segs, steps, prevSteps, roundGroups) => steps.map((st) => ({ ...st,
    first: segs.findIndex((x) => x.s === st.s), last: segs.findIndex((x) => x.e === st.e), callId: nameCall(st, prevSteps, roundGroups) }));
  let cur = { setId: v1.setId, version: 1, segs: v1.segs };
  cur.steps = placeSteps(cur.segs, ctxSteps(byTag('context', 'r0a')[0]), [], groupCalls);
  await W.sealSet(run, v1.setId, cur.steps, { finishGroupStage: true });

  // context 회차
  await W.startStage(run, 'context');
  const roundInfo = new Map(res.rounds.map((x) => [x.round, x]));
  let reviewCount = 0, lastState = null;
  const valid = (ans) => (Array.isArray(ans?.problems) ? ans.problems : []).filter((p) => p && typeof p === 'object' && ['missing', 'mixed', 'redundant', 'order'].includes(p.type));
  for (let r = 0; ; r++) {
    const [ca, cb] = [byTag('context', `r${r}a`)[0], byTag('context', `r${r}b`)[0]];
    expect(JSON.stringify(ctxSteps(ca).map((x) => [x.s, x.e, x.name])) === JSON.stringify(cur.steps.map((x) => [x.s, x.e, x.name])), `${r}회차 입력 단계`, cur.steps.length, ctxSteps(ca).length);
    const round = await W.openRound(run, r, cur.setId);
    // W5/W6: a·b 호출 끝 + 그 답의 문제 행(같은 트랜잭션), b에서 회차에 a·b 호출 연결
    const toRows = (ans) => valid(ans).map((p) => ({ type: p.type, stepIdx: p.ids.map((x) => Number(x) - 1), why: String(p.why ?? '') }));
    const a = await plainCall(ca, 'context', r, 'a', null, (t) => W.writeProblems(t, round, 'a', toRows(ca.answer)));
    await plainCall(cb, 'context', r, 'b', null, async (t, b) => { await W.writeProblems(t, round, 'b', toRows(cb.answer)); await W.attachRoundCalls(t, round, a, b); });
    const probs = (await q(`SELECT id, type, step_idx, why FROM ${S}.problem_agreed WHERE round_id=$1 ORDER BY ord`, [round])).rows
      .map((p) => ({ ...p, ids: (Array.isArray(p.step_idx) ? p.step_idx : String(p.step_idx).replace(/[{}]/g, '').split(',')).map((x) => Number(x) + 1) }));
    const next = roundInfo.get(r + 1);
    const want = r === 0 ? res.ctx0.problems : (roundInfo.get(r + 1)?.problems ?? res.ctx.problems);
    expect(JSON.stringify(probs.map((p) => [p.type, p.ids])) === JSON.stringify(want.map((p) => [p.type, p.ids])), `${r}회차 두 번 다 짚은 문제`,
      probs.map((p) => [p.type, p.ids]), want.map((p) => [p.type, p.ids]));

    if (!probs.length) { await W.commitRound(run, round, { state: 'passed' }); lastState = 'passed'; break; }
    if (!next) { await W.commitRound(run, round, { state: 'stopped', stopReason: 'max_rounds' }); lastState = 'stopped'; break; }

    // ---- 다음 회차(r+1)에서 이 문제들을 처리(loop2.py run_bu)
    const R1 = r + 1, steps = cur.steps;
    const owner = (type) => { const m = new Map(); for (const p of probs) if (p.type === type) for (const i of p.ids) if (!m.has(i)) m.set(i, p); return m; };
    const missing = owner('missing'), mixed = owner('mixed');
    const red = new Set(probs.filter((p) => p.type === 'redundant').flatMap((p) => p.ids));
    const reviews = [];   // 회차 마무리(W13)에서 함께 쓰는 사람 확인(순서 모순)
    for (const p of probs.filter((x) => x.type === 'order')) for (const i of p.ids) reviews.push({ problem_id: p.id, start_ms: steps[i - 1].s, end_ms: steps[i - 1].e, reason: 'order', why: p.why });
    const segsOf = (st) => cur.segs.slice(st.first, st.last + 1);
    const targets = [];
    for (const [i, p] of missing) {
      const sg = segsOf(steps[i - 1]).reduce((m, x) => (x.e - x.s > m.e - m.s ? x : m));
      if (sg.e - sg.s >= 2 * minLen) targets.push({ i, p, sg, tried: false });
    }
    // 점진 재분할(step_down): k마다 라벨 호출 프롬프트의 "segment T00J (s-e s)"가 시도 T의 조각이다.
    const accepted = new Map();
    let pending = [...targets];
    for (let k = 1; k <= cfg.max_steps && pending.length; k++) {
      const labs = byTag('label', `r${R1}k${k}`);
      if (!labs.length) break;
      const layout = layoutOf(labs[0]).map((L) => ({ ...L, t: Math.floor(L.id / 1000) }));
      const trials = new Map();
      for (const L of layout) {
        const tg = pending.find((x) => x.sg.s <= L.s && L.e <= x.sg.e);
        if (!trials.has(L.t)) trials.set(L.t, { tg, parts: [] });
        trials.get(L.t).parts.push(L);
      }
      for (const tr of trials.values()) {   // W10 시도 시작
        tr.tg.tried = true;
        tr.rs = await W.startResplit(run, tr.tg.p.id, tr.tg.sg, k, tr.parts.map((L) => ({ s: L.s, e: L.e })));
        remember(tr.rs.parts);
      }
      // 조각 라벨 호출: 라벨 행 + 각 시도의 조각이 쓰는 라벨(같은 트랜잭션)
      const labs2 = await labelCalls(W, run, clip, labs, R1, ctx, async (t, L, labelId) => {
        const tr = trials.get(Math.floor(L.id / 1000));
        await W.bindPart(t, tr.rs.id, ctx.segOf(L.s, L.e), labelId);
      });
      // 확인 호출: 확인한 사례마다 결과(같은 트랜잭션). 확인에 없는 시도는 조각 라벨이 같아 건너뛴 것 -> W11
      const ver = byTag('verify', `r${R1}k${k}`)[0];
      const cases = new Set(ver ? [...ver.prompt.matchAll(/^case (\d+):/gm)].map((m) => +m[1]) : []);
      const fixed = new Map((ver?.answer?.results ?? []).filter((x) => x && 'case' in x).map((x) => [Number(x.case), Boolean(x.fixed)]));
      if (ver) {
        await plainCall(ver, 'verify', R1, null, null, async (t, callId) => {
          for (const [tn, tr] of trials) if (cases.has(tn)) await W.verifyResult(t, tr.rs.id, callId, tn, fixed.get(tn) ?? false);
        });
      }
      for (const [tn, tr] of trials) {
        if (!cases.has(tn)) await W.sameLabels(tr.rs.id);
        if (cases.has(tn) && fixed.get(tn)) accepted.set(tr.tg.i, tr.parts.map((L) => ({ s: L.s, e: L.e, segId: ctx.segOf(L.s, L.e), labelId: labs2.get(L.id).labelId })));
      }
      // 이번 k에 시도가 없는 목표 = KTS가 k개 경계를 못 냄(too_short) -> W12
      const inTrial = new Set([...trials.values()].map((tr) => tr.tg));
      for (const tg of pending.filter((x) => !inTrial.has(x))) {
        await W.addReview({ pipeline_run_id: run, round_id: round, problem_id: tg.p.id, start_ms: tg.sg.s, end_ms: tg.sg.e, reason: 'too_short', why: `missing: ${tg.p.why}` });
        reviewCount++;
      }
      pending = pending.filter((x) => inTrial.has(x) && !accepted.has(x.i));
    }
    for (const tg of pending) {
      await W.addReview({ pipeline_run_id: run, round_id: round, problem_id: tg.p.id, start_ms: tg.sg.s, end_ms: tg.sg.e, reason: 'no_signal', why: `missing: ${tg.p.why}` });
      reviewCount++;
    }

    // 다시 묶기 호출(섞인 단계, 채택된 빠진 단계)
    const roundGroups = [];
    let pg = null;
    for (const c of calls.filter((x) => x.kind === 'group' && x.tag.startsWith(`r${R1}`))) { pg = await plainCall(c, 'group', R1, null, pg); roundGroups.push({ c, id: pg }); }
    const regrouped = (i) => roundGroups.find(({ c }) => c.tag === `r${R1}mix${i}`);
    const splits = (c) => {   // loop2.py group: 시작점만 믿고 빈 곳 없이 나눈 단계 수
      const L = groupLines(c).length;
      const firsts = (c.answer?.steps ?? []).filter((x) => x && 'first' in x).map((x) => Number(x.first)).filter((x) => x >= 1 && x <= L);
      return new Set([1, ...firsts]).size;
    };
    // 문제 처리 기록
    const merged = new Set();
    for (let i = 2; i <= steps.length; i++) {
      const busy = (x) => accepted.has(x) || (mixed.has(x) && segsOf(steps[x - 1]).length >= 2);
      if (red.has(i) && red.has(i - 1) && !busy(i)) { merged.add(i); merged.add(i - 1); }
    }
    const actions = [];
    let changed = 0;
    for (const p of probs) {
      for (const i of p.ids) {
        const row = { problem_id: p.id, step_idx: i - 1 };
        if (p.type === 'order') Object.assign(row, { action: 'review', outcome: 'sent_to_review' });
        else if (p.type === 'missing') {
          const tg = targets.find((x) => x.i === i);
          if (missing.get(i) !== p) Object.assign(row, { action: 'skip', outcome: 'unchanged', note: 'same step handled by an earlier missing problem' });
          else if (!tg) Object.assign(row, { action: 'skip', outcome: 'unchanged', note: 'longest segment shorter than 2 x min_len' });
          else if (accepted.has(i)) { Object.assign(row, { action: 'resplit', outcome: 'changed', call_id: roundGroups.find(({ c }) => c.tag === `r${R1}miss${i}`)?.id ?? null }); changed++; }
          else Object.assign(row, { action: tg.tried ? 'resplit' : 'review', outcome: 'sent_to_review' });
        } else if (p.type === 'mixed') {
          const g = regrouped(i);
          if (mixed.get(i) !== p) Object.assign(row, { action: 'skip', outcome: 'unchanged', note: 'same step handled by an earlier mixed problem' });
          else if (accepted.has(i)) Object.assign(row, { action: 'skip', outcome: 'unchanged', note: 'step handled as missing' });
          else if (g) { const two = splits(g.c) >= 2; Object.assign(row, { action: 'regroup', outcome: two ? 'changed' : 'unchanged', call_id: g.id }); changed += two; }
          else Object.assign(row, { action: 'skip', outcome: 'unchanged', note: 'step has a single segment' });
        } else if (merged.has(i)) Object.assign(row, { action: 'merge', outcome: 'changed' });
        else Object.assign(row, { action: 'skip', outcome: 'unchanged', note: 'no adjacent redundant step' });
        actions.push(row);
      }
    }
    changed += [...merged].filter((i) => merged.has(i - 1) && !merged.has(i - 2)).length;
    expect(changed === next.changed, `${R1}회차 바뀐 단계 수`, changed, next.changed);
    expect(JSON.stringify([...accepted.keys()].sort((x, y) => x - y)) === JSON.stringify(next.missing_split), `${R1}회차 재분할 채택 단계`, [...accepted.keys()], next.missing_split);
    reviewCount += reviews.length;

    // W13 회차 마무리: 사람 확인 + 처리 기록 + (고쳤으면) 새 세트·단계·봉인 + 회차 상태
    const nextCtx = byTag('context', `r${R1}a`)[0];
    if (!nextCtx) {
      await W.commitRound(run, round, { reviews, actions, state: 'stopped', stopReason: 'no_change' });
      lastState = 'stopped'; break;
    }
    const segs2 = cur.segs.flatMap((x) => {
      for (const [i, parts] of accepted) if (targets.find((t) => t.i === i).sg === x) return parts;
      return [x];
    });
    const steps2 = placeSteps(segs2, ctxSteps(nextCtx), steps, roundGroups);
    const setId = await W.commitRound(run, round, { reviews, actions, state: 'revised', newSet: { version: cur.version + 1, parentId: cur.setId, segs: segs2, steps: steps2 } });
    cur = { setId, version: cur.version + 1, segs: segs2, steps: steps2 };
  }
  // W14 실행 끝
  await W.finishRun(run, lastState === 'passed' && !reviewCount ? 'succeeded' : 'needs_review', cur.setId);

  // ---- 402 result.json과 맞춰 보기(DB에서 다시 읽음)
  // 읽기 뷰로 다시 읽어서 비교한다(label_export: 작은 구간·단계 두 층, run_progress, review_queue).
  const exp = (layer) => q(`SELECT start_s, end_s, label, label_source, final FROM ${S}.label_draft WHERE pipeline_run_id=$1 AND layer=$2 ORDER BY idx`, [run, layer]);
  const fine = (await exp('fine')).rows;
  expect(fine.every((x) => x.final) && JSON.stringify(fine.slice(1).map((x) => Number(x.start_s))) === JSON.stringify(res.fine), '최종 작은 경계(label_export fine)', fine.length - 1, res.fine.length);
  const st = (await exp('step')).rows.map((x) => ({ name: x.label, s: Number(x.start_s), e: Number(x.end_s) }));
  expect(JSON.stringify(st) === JSON.stringify(res.steps.map((x) => ({ name: x.name, s: x.s, e: x.e }))), '최종 단계(label_export step: 이름·범위)', st.length, res.steps.length);
  const nFine = (await q(`SELECT count(*)::int n FROM ${S}.label_draft f JOIN ${S}.label_draft g ON g.pipeline_run_id=f.pipeline_run_id AND g.layer='step'
    AND f.start_s >= g.start_s AND f.end_s <= g.end_s WHERE f.pipeline_run_id=$1 AND f.layer='fine' GROUP BY g.idx ORDER BY g.idx`, [run])).rows.map((x) => x.n);
  expect(JSON.stringify(nFine) === JSON.stringify(res.steps.map((x) => x.n_fine)), '단계마다 작은 구간 수', nFine, res.steps.map((x) => x.n_fine));
  const pr = (await q(`SELECT state, current_stage, rounds, open_reviews, calls_succeeded + calls_failed AS calls, steps FROM ${S}.run_progress WHERE pipeline_run_id=$1`, [run])).rows[0];
  expect(pr.current_stage === 'done' && pr.open_reviews === res.review.length && pr.steps === res.steps.length && pr.calls === res.luna_calls,
    '진행률(run_progress)', pr, { current_stage: 'done', open_reviews: res.review.length, steps: res.steps.length, calls: res.luna_calls });
  const rv = (await q(`SELECT start_s, end_s, reason FROM ${S}.review_queue WHERE pipeline_run_id=$1`, [run])).rows.map((x) => `${Number(x.start_s)}-${Number(x.end_s)} ${x.reason}`).sort();
  const rvWant = res.review.map((x) => `${x.s}-${x.e} ${x.reason}`).sort();
  expect(JSON.stringify(rv) === JSON.stringify(rvWant), '사람 확인 목록(review_queue)', rv, rvWant);
  const nCalls = Number((await q(`SELECT count(*) n FROM ${S}.model_call WHERE pipeline_run_id=$1`, [run])).rows[0].n);
  expect(nCalls === res.luna_calls, '호출 수', nCalls, res.luna_calls);
  const sum = (await q(`SELECT run.state,
      (SELECT count(*)::int FROM ${S}.model_call WHERE pipeline_run_id=run.id AND state='failed') failed,
      (SELECT count(*)::int FROM ${S}.segment s JOIN ${S}.segment_label l ON l.segment_id=s.id WHERE s.pipeline_run_id=run.id AND l.missing) missing,
      (SELECT count(*)::int FROM ${S}.context_round WHERE pipeline_run_id=run.id) rounds,
      (SELECT count(*)::int FROM ${S}.resplit x JOIN ${S}.problem p ON p.id=x.problem_id JOIN ${S}.context_round c ON c.id=p.round_id WHERE c.pipeline_run_id=run.id) resplits,
      (SELECT count(*)::int FROM ${S}.resplit x JOIN ${S}.problem p ON p.id=x.problem_id JOIN ${S}.context_round c ON c.id=p.round_id WHERE c.pipeline_run_id=run.id AND x.unverified_reason IS NOT NULL) unverified,
      (SELECT count(*)::int FROM ${S}.problem_action a JOIN ${S}.problem p ON p.id=a.problem_id JOIN ${S}.context_round c ON c.id=p.round_id WHERE c.pipeline_run_id=run.id) actions
    FROM ${S}.pipeline_run run WHERE run.id=$1`, [run])).rows[0];
  return { clip, run, minutes: (n / 60).toFixed(1), calls: nCalls, ...sum, reviews: rv.length, diffs };
}

if (process.argv[1] && import.meta.url.endsWith(process.argv[1].replace(/\\/g, '/').split('/').pop())) {
  let failed = 0;
  const clips = readdirSync(runsDir).filter((x) => existsSync(join(runsDir, x, 'result.json'))).sort();
  const runs = [];
  for (const clip of clips) {
    try {
      const r = await replayClip(clip);
      runs.push(r.run);
      if (r.diffs.length) failed++;
      console.log(`${r.diffs.length ? 'FAIL' : 'PASS'} ${clip} · ${r.minutes}분 · 호출 ${r.calls}(실패 ${r.failed}) · 회차 ${r.rounds} · 재분할 ${r.resplits}(확인 없이 ${r.unverified}) · ` +
        `처리 기록 ${r.actions} · 사람 확인 ${r.reviews} · 답에 빠진 라벨 ${r.missing} · ${r.state}`);
      for (const d of r.diffs) console.log('   -', d);
    } catch (e) {
      failed++;
      console.log(`FAIL ${clip} · DB가 거절 -> ${e.message.split('\n')[0]}${e.where ? ' @ ' + e.where.split('\n')[0] : ''}`);
    }
  }
  const ver = (await q('SHOW server_version')).rows[0].server_version;
  console.log(`\n${clips.length - failed}/${clips.length} 클립 일치 · PostgreSQL ${ver}`);
  process.exit(failed ? 1 : 0);
}
