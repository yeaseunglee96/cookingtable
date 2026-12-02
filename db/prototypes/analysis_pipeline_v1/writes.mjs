// 쓰기 순서 계약(WRITE_CONTRACT.md)의 참조 구현. Spring 쓰기 클래스(Requests/Api와 분리)가 같은 순서·같은 트랜잭션 경계로 쓰면 된다.
// 메서드 하나 = 트랜잭션 하나. 모든 트랜잭션은 fence(request 행 FOR UPDATE + attempt/epoch/lease 확인)로 시작하고 lease를 연장한다.
// fence가 실패하면 아무것도 쓰지 않고 409 stale_attempt로 끝난다.
import { S, sha, randomUUID, ins, fenceOk } from './lib.mjs';

export class StaleAttempt extends Error {
  constructor() { super('409 stale_attempt'); this.code = 'stale_attempt'; }
}

export function pipelineWrites(db, { attemptId, epoch, workerId, leaseSeconds = 60 }) {
  // 공통: fence -> 본문 -> lease 연장. 본문에서 예외가 나면 전부 되돌린다.
  async function tx(fn) {
    return db.transaction(async (t) => {
      if (!(await fenceOk(t, attemptId, epoch, workerId))) throw new StaleAttempt();
      const out = await fn(t);
      await t.query(`UPDATE ${S}.attempt SET heartbeat_at=clock_timestamp(), lease_until=clock_timestamp()+make_interval(secs => $2) WHERE id=$1`, [attemptId, leaseSeconds]);
      return out;
    });
  }
  // 파일은 해시 주소로 둔다. 같은 경로가 이미 있으면 내용(해시)이 같을 때만 그 행을 다시 쓰고(끊긴 호출을 같은 프롬프트로 다시 부를 때),
  // 다르면 409 file_conflict.
  async function file(t, runId, kind, key, bytes, extra = {}) {
    const h = bytes ? sha(bytes) : sha(key);
    const got = (await t.query(`SELECT id, sha256 FROM ${S}.run_file WHERE pipeline_run_id=$1 AND storage_key=$2`, [runId, key])).rows[0];
    if (got) {
      if (got.sha256 !== h) throw Object.assign(new Error('409 file_conflict: ' + key), { code: 'file_conflict' });
      return got.id;
    }
    return ins(t, 'run_file', { id: randomUUID(), pipeline_run_id: runId, kind, storage_key: key, sha256: h,
      size_bytes: bytes ? Math.max(1, bytes.length) : 1, attempt_id: attemptId, ...extra });
  }
  const stageSql = (t, runId, stage, state) => t.query(`UPDATE ${S}.stage_run SET state=$3, attempt_id=$4, started_at=coalesce(started_at,clock_timestamp()),
    finished_at=CASE WHEN $3 IN ('succeeded','failed') THEN clock_timestamp() END WHERE pipeline_run_id=$1 AND stage=$2`, [runId, stage, state, attemptId]);
  // 구간은 실행 안에서 범위로 하나뿐이다. 있으면 그 행을 쓰고 없으면 만든다(재시도·재분할이 같은 범위를 다시 만나도 한 행).
  async function segmentId(t, runId, s, e, splitFrom = null) {
    const got = (await t.query(`SELECT id FROM ${S}.segment WHERE pipeline_run_id=$1 AND start_ms=$2 AND end_ms=$3`, [runId, s, e])).rows[0];
    return got?.id ?? ins(t, 'segment', { id: randomUUID(), pipeline_run_id: runId, start_ms: s, end_ms: e, origin: splitFrom ? 'resplit' : 'kts', split_from_id: splitFrom });
  }

  return {
    tx,

    // W1. 실행 만들기: pipeline_run + 단계 5개(pending). request_id가 UNIQUE라 같은 요청으로 두 번 만들 수 없다.
    startRun: (run) => tx(async (t) => {
      await ins(t, 'pipeline_run', run);
      for (const st of ['embed', 'segment', 'label', 'group', 'context']) await ins(t, 'stage_run', { pipeline_run_id: run.id, stage: st });
      return run.id;
    }),

    // W2. 단계 시작(running). 앞 단계가 succeeded가 아니면 DB가 거절한다.
    startStage: (runId, stage) => tx((t) => stageSql(t, runId, stage, 'running')),
    // W2b. 단계 끝(succeeded). 결과가 갖춰졌는지(예: label은 세트 v1의 모든 구간이 쓰는 라벨을 가리킴)는 DB가 확인한다.
    finishStage: (runId, stage) => tx((t) => stageSql(t, runId, stage, 'succeeded')),

    // W3. 임베딩 끝: 임베딩 파일 등록 + embed succeeded. 청크 이어 하기는 파일로 하고 DB에는 결과 하나만.
    completeEmbedding: (runId, f) => tx(async (t) => {
      await file(t, runId, 'embedding', f.key, f.bytes ?? null, { row_count: f.rows, spec_sha256: f.spec });
      await stageSql(t, runId, 'embed', 'succeeded');
    }),

    // W4. 작은 구간 확정: KTS 파일 + 구간 + 세트 v1 + 세트 구성 + segment succeeded. 경계는 초 단위가 아니라 ms.
    commitSegments: (runId, f, boundsMs) => tx(async (t) => {
      await file(t, runId, 'kts', f.key, f.bytes ?? null, { spec_sha256: f.spec });
      const setId = await ins(t, 'segment_set', { id: randomUUID(), pipeline_run_id: runId, version: 1 });
      const segs = [];
      for (let i = 0; i < boundsMs.length - 1; i++) {
        const segId = await segmentId(t, runId, boundsMs[i], boundsMs[i + 1]);
        await ins(t, 'set_segment', { set_id: setId, idx: i, segment_id: segId });
        segs.push({ s: boundsMs[i], e: boundsMs[i + 1], segId });
      }
      await stageSql(t, runId, 'segment', 'succeeded');
      return { setId, segs };
    }),

    // W5. 호출 시작: 같은 call_key의 성공이 이미 있으면 새로 부르지 않고 그 호출과 답 파일 위치를 돌려준다(재개).
    //     답 본문은 DB에 두지 않으므로 답 파일(해시 주소)에서 읽는다. 없으면 프롬프트 파일과 started 행을 커밋한 뒤에 모델을 부른다.
    beginCall: (runId, c) => tx(async (t) => {
      const done = (await t.query(`SELECT mc.id, f.storage_key, f.sha256 FROM ${S}.model_call mc JOIN ${S}.run_file f ON f.id = mc.answer_file_id
        WHERE mc.pipeline_run_id=$1 AND mc.call_key=$2 AND mc.state='succeeded'`, [runId, c.call_key])).rows[0];
      if (done) return { id: done.id, reused: true, answerFile: { key: done.storage_key, sha256: done.sha256 } };
      const prompt = c.prompt ? await file(t, runId, 'prompt', c.prompt.key, c.prompt.bytes) : null;
      const id = await ins(t, 'model_call', { id: randomUUID(), pipeline_run_id: runId, purpose: c.purpose, round_no: c.round_no, pass: c.pass ?? null,
        tag: c.tag, call_key: c.call_key, call_method: c.call_method ?? 'headless', requested_model: c.requested_model, requested_settings: c.requested_settings ?? {},
        context_from_call_id: c.context_from_call_id ?? null, prompt_file_id: prompt, attempt_id: attemptId, epoch });
      return { id, reused: false };
    }),

    // W6. 호출 끝: 결과(성공·실패)와, 그 답으로 생기는 행(라벨·문제·확인 결과 등)을 한 트랜잭션에.
    //     그래서 '성공했는데 결과 행이 없는' 상태가 생기지 않는다. apply(t, callId)가 결과 행을 쓴다.
    endCall: (runId, callId, r, apply = null) => tx(async (t) => {
      const answer = r.answer ? await file(t, runId, 'answer', r.answer.key, r.answer.bytes) : null;
      const u = r.usage;
      // 답 본문은 답 파일에만 둔다(DB에 같은 내용을 두 번 두지 않음). 답에서 쓰는 내용은 apply가 표로 풀어 쓴다.
      await t.query(`UPDATE ${S}.model_call SET state=$2, error_code=$3, answer_file_id=$4, exit_code=$5, http_status=$6,
          usage_source=$7, input_tokens=$8, cached_input_tokens=$9, output_tokens=$10, reasoning_output_tokens=$11, cost_usd=$12,
          elapsed_ms=$13, actual_model=$14, actual_model_missing_reason=$15, finished_at=clock_timestamp()
        WHERE id=$1 AND state='started'`,
      [callId, r.state, r.error_code ?? null, answer, r.exit_code ?? null, r.http_status ?? null,
        u ? (r.usage_source ?? 'cli') : 'unavailable', u?.input_tokens ?? null, u?.cached_input_tokens ?? null, u?.output_tokens ?? null,
        u?.reasoning_output_tokens ?? null, r.cost_usd ?? null, r.elapsed_ms ?? null, r.actual_model ?? null, r.actual_model_missing_reason ?? null]);
      return apply ? apply(t, callId) : null;
    }),

    // W7. 재개 때: 이전 attempt가 시작만 하고 끝내지 못한 호출을 abandoned로 닫는다(사용량은 NULL 그대로).
    abandonStale: (runId) => tx(async (t) => (await t.query(`UPDATE ${S}.model_call SET state='abandoned', finished_at=clock_timestamp()
      WHERE pipeline_run_id=$1 AND state='started' AND attempt_id<>$2 RETURNING id`, [runId, attemptId])).rows.map((x) => x.id)),

    // W8. 세트 봉인: 단계 행 + 봉인 (+ v1이면 group 단계 완료). 봉인 검사(빈틈·라벨·맴돌기)는 DB가 한다.
    //     듬성 층을 KTS 분당 2개로 만들면(kts_snap) 그 KTS 결과 파일도 같은 트랜잭션에서 등록한다.
    sealSet: (runId, setId, steps, { finishGroupStage = false, coarseKts = null } = {}) => tx(async (t) => {
      if (coarseKts) await file(t, runId, 'kts', coarseKts.key, coarseKts.bytes ?? null, { spec_sha256: coarseKts.spec });
      for (const [i, st] of steps.entries()) {
        await ins(t, 'step', { set_id: setId, idx: i, first_idx: st.first, last_idx: st.last, name: st.name, source: st.source ?? 'group', name_call_id: st.callId ?? null });
      }
      await t.query(`UPDATE ${S}.segment_set SET sealed_at=clock_timestamp() WHERE id=$1`, [setId]);
      if (finishGroupStage) await stageSql(t, runId, 'group', 'succeeded');
    }),

    // W9. 회차 열기: 입력 세트 봉인·회차 순서·회차 상한·시간 상한은 DB가 확인한다.
    openRound: (runId, roundNo, inputSetId) => tx((t) => ins(t, 'context_round', { id: randomUUID(), pipeline_run_id: runId, round_no: roundNo, input_set_id: inputSetId })),

    // W10. 재분할 한 단계 시작: 조각 구간 + resplit + resplit_part(라벨은 조각 라벨 호출의 endCall에서 채운다).
    startResplit: (runId, problemId, target, k, partsMs) => tx(async (t) => {
      const rs = await ins(t, 'resplit', { id: randomUUID(), problem_id: problemId, segment_id: target.segId, k });
      const parts = [];
      for (const [j, p] of partsMs.entries()) {
        const segId = await segmentId(t, runId, p.s, p.e, target.segId);
        await ins(t, 'resplit_part', { resplit_id: rs, idx: j, segment_id: segId });
        parts.push({ ...p, segId });
      }
      return { id: rs, parts };
    }),

    // W11. 확인 없이 '못 고침'(조각 라벨이 모두 같음). DB가 라벨이 정말 같은지 확인한다.
    sameLabels: (resplitId) => tx((t) => t.query(`UPDATE ${S}.resplit SET unverified_reason='same_labels', fixed=false WHERE id=$1`, [resplitId])),

    // W12. 사람 확인 항목 하나(재분할이 못 고친 곳 등, 회차 마무리 전에 생기는 것).
    addReview: (row) => tx((t) => ins(t, 'review_item', { id: randomUUID(), ...row })),

    // W13. 회차 마무리: 사람 확인 -> 문제 처리 기록 -> (고쳤으면) 새 세트 구성·단계·봉인 -> 회차 상태를 한 트랜잭션에.
    //      중간에 실패하면 아무것도 남지 않아 같은 회차를 처음부터 다시 마무리하면 된다.
    commitRound: (runId, roundId, { reviews = [], actions = [], newSet = null, state, stopReason = null }) => tx(async (t) => {
      for (const r of reviews) await ins(t, 'review_item', { id: randomUUID(), pipeline_run_id: runId, round_id: roundId, ...r });
      for (const a of actions) await ins(t, 'problem_action', a);
      let setId = null;
      if (newSet) {
        setId = await ins(t, 'segment_set', { id: randomUUID(), pipeline_run_id: runId, version: newSet.version, parent_id: newSet.parentId });
        for (const [i, x] of newSet.segs.entries()) await ins(t, 'set_segment', { set_id: setId, idx: i, segment_id: x.segId, label_id: x.labelId });
        for (const [i, st] of newSet.steps.entries()) {
          await ins(t, 'step', { set_id: setId, idx: i, first_idx: st.first, last_idx: st.last, name: st.name, source: st.source ?? 'group', name_call_id: st.callId ?? null });
        }
        await t.query(`UPDATE ${S}.segment_set SET sealed_at=clock_timestamp() WHERE id=$1`, [setId]);
      }
      await t.query(`UPDATE ${S}.context_round SET state=$2, stop_reason=$3, output_set_id=$4, finished_at=clock_timestamp() WHERE id=$1`, [roundId, state, stopReason, setId]);
      return setId;
    }),

    // W14. 실행 끝: context 단계 완료 + 실행 상태 + 최종 세트(마지막 봉인 세트여야 함).
    finishRun: (runId, state, finalSetId) => tx(async (t) => {
      await stageSql(t, runId, 'context', 'succeeded');
      await t.query(`UPDATE ${S}.pipeline_run SET state=$2, final_set_id=$3, finished_at=clock_timestamp() WHERE id=$1`, [runId, state, finalSetId]);
    }),

    // W15 (v1.5). 실행 실패로 끝내기: worker가 더 진행할 수 없을 때(재시도 상한 retry_exhausted, 규칙 위반 rule_violation 등).
    //     끝난 실행은 다시 열 수 없고, 판정기(410)가 discard(analysis_failed)로 판정하면 정리 대상이 된다.
    failRun: (runId, errorCode) => tx((t) => t.query(`UPDATE ${S}.pipeline_run SET state='failed', error_code=$2, finished_at=clock_timestamp() WHERE id=$1`, [runId, errorCode])),

    // ---- endCall의 apply 안에서 쓰는 도우미(같은 트랜잭션)
    // 라벨 행 쓰기. rows: [{segId, missing} | {segId, verb, object, description, mixed}] -> 라벨 id 목록
    async writeLabels(t, callId, rows) {
      const ids = [];
      for (const r of rows) {
        const row = { id: randomUUID(), segment_id: r.segId, source: 'ai', call_id: callId };
        Object.assign(row, r.missing ? { missing: true } : { verb: r.verb, object: r.object, description: r.description ?? null, mixed: r.mixed });
        ids.push(await ins(t, 'segment_label', row));
      }
      return ids;
    },
    // 세트가 그 구간에 쓰는 라벨 고르기
    bindSet: (t, setId, segId, labelId) => t.query(`UPDATE ${S}.set_segment SET label_id=$3 WHERE set_id=$1 AND segment_id=$2`, [setId, segId, labelId]),
    // 재분할 조각이 쓰는 라벨 고르기
    bindPart: (t, resplitId, segId, labelId) => t.query(`UPDATE ${S}.resplit_part SET label_id=$3 WHERE resplit_id=$1 AND segment_id=$2`, [resplitId, segId, labelId]),
    // 맥락 분석 답의 문제 행 쓰기(a·b 각각) + b까지 끝났으면 회차에 a·b 호출 연결
    async writeProblems(t, roundId, pass, problems) {
      for (const [ord, p] of problems.entries()) {
        await ins(t, 'problem', { id: randomUUID(), round_id: roundId, pass, ord, type: p.type, step_idx: p.stepIdx, why: p.why ?? null });
      }
    },
    attachRoundCalls: (t, roundId, a, b) => t.query(`UPDATE ${S}.context_round SET call_a_id=$2, call_b_id=$3 WHERE id=$1`, [roundId, a, b]),
    // 확인 호출 결과(사례 번호 -> 고침/못 고침)
    verifyResult: (t, resplitId, callId, caseNo, fixed) => t.query(`UPDATE ${S}.resplit SET verify_call_id=$2, verify_case=$3, fixed=$4 WHERE id=$1`, [resplitId, callId, caseNo, fixed]),
  };
}

// DB 오류 메시지가 재시도 상한이면 true. worker는 이때 W15 failRun(runId, 'retry_exhausted')로 끝낸다.
export const isRetryExhausted = (e) => /retry_exhausted/.test(e?.message ?? '');

// v1.5 판정·정리 쪽 쓰기. worker(attempt)가 아니라 판정기(410)·정리 작업이 쓰므로 fence를 쓰지 않는다.
// 대신 DB 함수가 request 행을 fence()와 같은 방식으로 잠그고, lease가 살아 있는 attempt가 있으면 거절한다.
export function retentionWrites(db) {
  return {
    // W16. 리워드 판정 적기. 보존 상태 변경과 공개 읽기 모델(keep이면 복사, discard면 지움)은 트리거가 같은 트랜잭션에서 한다.
    recordVerdict: (runId, v) => db.transaction(async (t) => {
      const id = randomUUID();
      await t.query(`INSERT INTO ${S}.run_verdict(id, request_id, pipeline_run_id, verdict, judge_version, score, reason_code, reason, decided_by,
          input_sha256, config_sha256, pipeline_version, run_state, duration_ms)
        SELECT $1, request_id, id, $3, $4, $5, $6, $7, $8, input_sha256, config_sha256, pipeline_version, state, duration_ms
          FROM ${S}.pipeline_run WHERE id = $2`, [id, runId, v.verdict, v.judge_version, v.score ?? null, v.reason_code, v.reason ?? null, v.decided_by]);
      const got = (await t.query(`SELECT 1 FROM ${S}.run_verdict WHERE id=$1`, [id])).rows.length;
      if (!got) throw Object.assign(new Error(`run ${runId} does not exist (already purged?)`), { code: 'not_found' });
      return id;
    }),
    // W17. 정리 대기열에서 하나 집어 정리. 여러 정리 작업이 동시에 돌아도 SKIP LOCKED로 서로 다른 실행을 집는다.
    //      graceMs: 판정 뒤 이 시간이 지난 폐기만(이의 제기·되돌림 여유). 집은 실행의 파일 경로는 file_gc로 옮겨진다.
    purgeNext: ({ graceMs = 0, chunkPrefix = (runId) => `chunks/${runId}/` } = {}) => db.transaction(async (t) => {
      const v = (await t.query(`SELECT pipeline_run_id FROM ${S}.run_verdict
        WHERE verdict='discard' AND purged_at IS NULL AND decided_at <= clock_timestamp() - make_interval(secs => $1::double precision / 1000)
        ORDER BY decided_at LIMIT 1 FOR UPDATE SKIP LOCKED`, [graceMs])).rows[0];
      if (!v) return null;
      const n = (await t.query(`SELECT ${S}.purge_run($1, $2) AS n`, [v.pipeline_run_id, chunkPrefix(v.pipeline_run_id)])).rows[0].n;
      return { runId: v.pipeline_run_id, filesQueued: Number(n) };
    }),
    // 정리 작업이 아닌 곳에서 특정 실행을 바로 정리할 때(시험·운영 도구).
    purgeRun: (runId, chunkPrefix = null) => db.transaction(async (t) => Number((await t.query(`SELECT ${S}.purge_run($1, $2) AS n`, [runId, chunkPrefix])).rows[0].n)),
    // worker가 다시 오지 않는 실행을 끝냄(스케줄러). lease가 살아 있으면 DB가 거절한다.
    failWithoutWorker: (runId, code) => db.transaction((t) => t.query(`SELECT ${S}.fail_run_without_worker($1, $2)`, [runId, code])),
  };
}
