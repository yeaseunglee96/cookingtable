// 실제 Gemini 판독과, 같은 절차를 정답 라벨로 판독한 오라클(S15P31E109-94 방식)을 같은 정답으로 채점한다.
import fs from 'node:fs';
import path from 'node:path';
import { ROOT, CONFIG, RUN, dump, load, sha, readAnswers, truthAt, nextTimes, boundaries, score } from './common.mjs';

const ansFile = path.join(ROOT, CONFIG.answers_local);
const ans = readAnswers(ansFile), truth = ans.slice(1).map(r => r.start);
const real = load(path.join(RUN, 'reads.json'), {});

// 오라클: 같은 적응형 절차를 정답 범주로 판독
const oracle = {};
for (let need = nextTimes(oracle, CONFIG.duration_s); need.length; need = nextTimes(oracle, CONFIG.duration_s)) for (const t of need) oracle[t] = truthAt(ans, t);

const minutes = CONFIG.duration_s / 60;
const evaluate = (reads, name) => ({
  name, frames: Object.keys(reads).length, frames_per_min: +(Object.keys(reads).length / minutes).toFixed(1),
  ...Object.fromEntries([true, false].map(sm => [sm ? 'smoothed' : 'raw', (() => { const b = boundaries(reads, sm); return { n_boundaries: b.length, mean_width_s: +(b.reduce((s, x) => s + x.width, 0) / (b.length || 1)).toFixed(2), scores: CONFIG.tolerances_s.map(t => score(truth, b, t)) }; })()]))
});

// 프레임 단위 판독 정확도: 실제 판독 라벨 vs 그 시각의 정답 범주
const frames = Object.entries(real).map(([t, c]) => ({ t: +t, read: c, truth: truthAt(ans, +t) })).sort((a, b) => a.t - b.t);
const confusion = {};
for (const f of frames) { const k = `${f.truth} → ${f.read}`; confusion[k] = (confusion[k] || 0) + 1; }
const calls = fs.readdirSync(path.join(RUN, 'calls')).map(d => ({ call: d, ...load(path.join(RUN, 'calls', d, 'receipt.json'), {}) }));
const usage = k => calls.reduce((s, c) => s + (c.usage?.[k] || 0), 0);

const result = {
  jira: CONFIG.jira, video_id: CONFIG.video_id, answers: CONFIG.answers_ref, answers_sha256: sha(fs.readFileSync(ansFile)),
  n_truth_boundaries: truth.length, duration_s: CONFIG.duration_s,
  real: evaluate(real, 'gemini-3.8-flash 적응형'), oracle: evaluate(oracle, '오라클 적응형 (같은 절차, 정답 범주로 판독)'),
  frame_accuracy: { frames: frames.length, correct: frames.filter(f => f.read === f.truth).length, unknown: frames.filter(f => f.read === 'unknown').length, confusion },
  usage: { requests: calls.length, validated: calls.filter(c => c.validated).length, failed: calls.filter(c => !c.validated).length, missing_usage_calls: calls.filter(c => !c.usage).map(c => c.call), total_tokens_recorded: usage('totalTokenCount'), prompt_tokens: usage('promptTokenCount'), output_tokens: usage('candidatesTokenCount'), thought_tokens: usage('thoughtsTokenCount'), actual_models: [...new Set(calls.map(c => c.actual_model))] },
  frames
};
dump(path.join(RUN, 'result.json'), result);
const line = r => r.smoothed.scores.map(s => `±${s.tol}s R ${(s.recall * 100).toFixed(1)}% P ${(s.precision * 100).toFixed(1)}%`).join(' | ') + ` | 오차 ${r.smoothed.scores.at(-1).mean_error_s?.toFixed(2)}초 | 예측 ${r.smoothed.n_boundaries}개 | ${r.frames}장(${r.frames_per_min}/분)`;
console.log('실제  :', line(result.real));
console.log('오라클:', line(result.oracle));
console.log('평활화 없음 실제:', result.real.raw.scores.map(s => `±${s.tol} R ${(s.recall * 100).toFixed(1)} P ${(s.precision * 100).toFixed(1)}`).join(' | '), `예측 ${result.real.raw.n_boundaries}`);
console.log('프레임 정확도:', result.frame_accuracy.correct, '/', frames.length, 'unknown', result.frame_accuracy.unknown);
console.log('혼동 상위:', Object.entries(confusion).filter(([k]) => !k.split(' → ').every((x, i, a) => x === a[0])).sort((a, b) => b[1] - a[1]).slice(0, 8));
console.log('사용량:', JSON.stringify(result.usage));
