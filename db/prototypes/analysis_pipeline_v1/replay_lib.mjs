// 402 실행 기록 재생에 함께 쓰는 부분: 기록 읽기, 프롬프트에서 구간·단계 읽기, 호출 장부 입력 만들기, 라벨 호출 묶음 처리.
import { readFileSync, readdirSync, existsSync } from 'node:fs';
import { join } from 'node:path';
import { sha } from './lib.mjs';

export const MS = 1000;
export const json = (p) => { try { return JSON.parse(readFileSync(p, 'utf8')); } catch { return null; } };

// 기록 읽기: calls/<순번>_<종류>_<태그>/{prompt.txt, answer.json, receipt.json}
// 402 기록의 prompt.txt는 Windows에서 써서 줄 끝이 CRLF다. 해시는 원본 바이트로, 내용 읽기는 LF로 맞춰서 한다.
export function readCalls(dir) {
  return readdirSync(join(dir, 'calls')).sort().map((name) => {
    const m = name.match(/^(\d{3})_(label|group|verify|context)_(.+)$/);
    const f = (x) => join(dir, 'calls', name, x);
    return { name, kind: m[2], tag: m[3], promptBytes: readFileSync(f('prompt.txt')), prompt: readFileSync(f('prompt.txt'), 'utf8').replace(/\r\n/g, '\n'),
      answer: json(f('answer.json')), answerBytes: existsSync(f('answer.json')) ? readFileSync(f('answer.json')) : null, receipt: json(f('receipt.json')) };
  });
}
// 묶기 호출 프롬프트에 든 구간 범위(이름을 낸 호출 찾기용)
export const groupLines = (c) => [...c.prompt.matchAll(/^(\d+) \| (\d+)-(\d+) \| /gm)].map((m) => ({ s: +m[2] * MS, e: +m[3] * MS }));
// 맥락 분석 프롬프트의 단계 목록: "번호 | 시작-끝 | 동사 대상 | 이름 | mixed=…"
export const ctxSteps = (c) => c.prompt.split('\n').filter((l) => /^\d+ \| \d+-\d+ \| .* \| mixed=(true|false)$/.test(l)).map((l) => {
  const f = l.split(' | ');
  const [s, e] = f[1].split('-').map(Number);
  return { s: s * MS, e: e * MS, name: f.slice(3, -1).join(' | ') };
});
export const layoutOf = (c) => [...c.prompt.matchAll(/^segment (\d+) \((\d+)-(\d+) s\)/gm)].map((m) => ({ id: +m[1], s: +m[2] * MS, e: +m[3] * MS }));

// 기록 한 건을 호출 장부 형태로(W5 beginCall / W6 endCall 입력)
export function callInput(clip, c, purpose, round, pass, contextFrom = null) {
  const rc = c.receipt ?? {};
  return {
    begin: { purpose, round_no: round, pass, tag: c.tag, call_key: sha(`${purpose}|${pass ?? ''}|${c.prompt}`), requested_model: rc.requested_model ?? 'gpt-6-luna',
      requested_settings: { runner: 'codex exec', images: rc.images ?? 0 }, context_from_call_id: contextFrom,
      prompt: { key: `${clip}/calls/${c.name}/prompt.txt`, bytes: c.promptBytes } },
    end: (failed = null) => ({ state: failed || !c.answer ? 'failed' : 'succeeded', error_code: failed ?? (c.answer ? null : 'no_answer'),
      answer: c.answerBytes ? { key: `${clip}/calls/${c.name}/answer.json`, bytes: c.answerBytes } : null,
      exit_code: rc.returncode ?? null, usage: rc.usage ?? null, elapsed_ms: rc.elapsed_s != null ? Math.round(rc.elapsed_s * MS) : null,
      actual_model: rc.actual_runtime_model ?? null, actual_model_missing_reason: rc.actual_runtime_model ? null : (rc.actual_runtime_model_missing_reason ?? 'unknown') }),
  };
}

// 라벨 호출 묶음(loop.py label): 답이 구간을 빠뜨리면 같은 입력으로 한 번 더 부르고 앞 답은 버린다.
// 마지막으로 행이 있던 답이 쓰이고, 나머지 시도는 failed(incomplete_answer / no_answer). 쓰인 답의 라벨은 그 호출의 endCall과 같은 트랜잭션에.
// onLabels(t, layoutRow, labelId)로 세트나 재분할 조각에 라벨을 연결한다. 돌려주는 값: {프롬프트 번호 -> {s,e,labelId,verb,object}}
export async function labelCalls(W, runId, clip, list, round, ctx, onLabels) {
  const out = new Map();
  for (let i = 0; i < list.length;) {
    let j = i;
    while (j + 1 < list.length && list[j + 1].prompt === list[i].prompt) j++;
    const layout = layoutOf(list[i]);
    let got = new Map(), used = null;
    for (let a = i; a <= j; a++) {
      const rows = Array.isArray(list[a].answer?.segments) ? list[a].answer.segments : null;
      if (rows && rows.length) { got = new Map(rows.filter((r) => r && 'id' in r).map((r) => [Number(r.id), r])); used = a; }
    }
    for (let a = i; a <= j; a++) {
      const io = callInput(clip, list[a], 'label', round, null, ctx.lastLabelCall);
      const { id } = await W.beginCall(runId, io.begin);
      if (a !== used) { await W.endCall(runId, id, io.end(list[a].answer ? 'incomplete_answer' : 'no_answer')); continue; }
      ctx.lastLabelCall = id;
      await W.endCall(runId, id, io.end(), async (t, callId) => {
        const rows = layout.map((L) => {
          const r = got.get(L.id), verb = r ? String(r.verb ?? '') : '';
          return !r || !/^[a-z_]{1,32}$/.test(verb) ? { segId: ctx.segOf(L.s, L.e), missing: true }
            : { segId: ctx.segOf(L.s, L.e), verb, object: String(r.object ?? '').toLowerCase().trim(), description: String(r.desc ?? ''), mixed: Boolean(r.mixed) };
        });
        const ids = await W.writeLabels(t, callId, rows);
        for (const [k, L] of layout.entries()) {
          out.set(L.id, { ...L, labelId: ids[k], verb: rows[k].missing ? '' : rows[k].verb, object: rows[k].missing ? '' : rows[k].object });
          if (onLabels) await onLabels(t, L, ids[k]);
        }
      });
    }
    i = j + 1;
  }
  return out;
}

