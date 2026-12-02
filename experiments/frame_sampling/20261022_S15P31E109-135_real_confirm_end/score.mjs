// Score both procedures on the same answers with the S15P31E109-100 scoring functions (common.mjs, unchanged).
//   node score.mjs            -> runs/<run_id>/result.json per video and runs/summary.json
// A = S15P31E109-100 procedure on its own reads (must reproduce that pilot's numbers)
// B = A + confirm read + end read, on S15P31E109-100 reads reused at the same times plus the new reads
// B_end / B_confirm = one rule only, computed only if every frame it needs has been read (else marked)
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { replay } from './procedure.mjs';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(HERE, '../../..');
const CFG = JSON.parse(fs.readFileSync(path.join(HERE, 'config.json'), 'utf8'));
const PREV = path.join(ROOT, CFG.prev_dir);
const load = (p, d) => fs.existsSync(p) ? JSON.parse(fs.readFileSync(p, 'utf8')) : d;
const dump = (p, o) => { fs.mkdirSync(path.dirname(p), { recursive: true }); fs.writeFileSync(p, JSON.stringify(o, null, 2) + '\n'); };
const sha = b => crypto.createHash('sha256').update(b).digest('hex');

const summary = {};
for (const [key, V] of Object.entries(CFG.videos)) {
  process.env.PILOT_CONFIG = V.prev_config;       // vocabulary for category() as in the pilot
  const C = await import(pathToFileURL(path.join(PREV, 'common.mjs')).href + `?v=${key}`);
  const prevCfg = load(path.join(PREV, V.prev_config));
  const dur = prevCfg.duration_s, minutes = dur / 60;
  const ansFile = path.join(ROOT, V.answers_local);
  const ans = C.readAnswers(ansFile), truth = ans.slice(1).map(r => r.start);
  const prevReads = load(path.join(PREV, 'runs', V.prev_run, 'reads.json'));
  const RUN = path.join(HERE, 'runs', V.run_id);
  const newReads = load(path.join(RUN, 'new_reads.json'), {});
  const all = { ...prevReads, ...newReads };

  const evalMap = (m, name) => {
    const b = C.boundaries(m, true);
    return { name, frames: Object.keys(m).length, frames_per_min: +(Object.keys(m).length / minutes).toFixed(1), n_boundaries: b.length,
             scores: prevCfg.tolerances_s.map(t => C.score(truth, b, t)), boundaries: b.map(x => ({ t: x.t, from: x.from, to: x.to })) };
  };
  const proc = (reads, opts) => {
    const r = replay(reads, dur, opts);
    if (r.needed) return { unavailable: `needs ${r.needed.length} unread frame(s): ${r.needed.join(',')}` };
    return { map: Object.fromEntries(r.visited.map(t => [t, r.eff[t]])), overrides: r.overrides };
  };
  const oracle = opts => {   // same procedure, answer category as the read
    const reads = {};
    for (let i = 0; i < 300; i++) { const r = replay(reads, dur, opts); if (!r.needed) return Object.fromEntries(r.visited.map(t => [t, r.eff[t]])); for (const t of r.needed) reads[t] = C.truthAt(ans, t); }
    throw new Error('oracle did not converge');
  };

  const variants = { A: { confirm: false, end: false }, B: { confirm: true, end: true }, B_end: { confirm: false, end: true }, B_confirm: { confirm: true, end: false },
                    B2_both_sides: { confirm: true, end: true, bothSides: true } };
  const out = { jira: CFG.jira, video: key, video_id: prevCfg.video_id, answers: prevCfg.answers_ref, answers_sha256: sha(fs.readFileSync(ansFile)),
                n_truth_boundaries: truth.length, duration_s: dur, real: {}, oracle: {} };
  for (const [name, opts] of Object.entries(variants)) {
    const src = name === 'A' ? prevReads : all;
    const p = proc(src, { ...opts, off: CFG.procedure.confirm_offset_s });
    out.real[name] = p.unavailable ? { unavailable: p.unavailable } : { ...evalMap(p.map, name), overrides: p.overrides,
      reused_frames: Object.keys(p.map).filter(t => t in prevReads).length, new_frames: Object.keys(p.map).filter(t => !(t in prevReads)).length };
    out.oracle[name] = evalMap(oracle({ ...opts, off: CFG.procedure.confirm_offset_s }), name + ' oracle');
  }
  // check: A must equal the pilot's published real result (smoothed)
  const pub = load(path.join(PREV, 'runs', V.prev_run, 'result.json')).real.smoothed.scores;
  out.reproduces_pilot = JSON.stringify(pub.map(s => [s.tp, s.n_pred])) === JSON.stringify(out.real.A.scores.map(s => [s.tp, s.n_pred]));
  out.new_frame_reads = Object.entries(newReads).map(([t, c]) => ({ t: +t, read: c, truth: C.truthAt(ans, +t) })).sort((a, b) => a.t - b.t);
  const calls = fs.existsSync(path.join(RUN, 'calls')) ? fs.readdirSync(path.join(RUN, 'calls')).map(d => ({ call: d, ...load(path.join(RUN, 'calls', d, 'receipt.json'), {}) })) : [];
  const u = k => calls.reduce((s, c) => s + (c.usage?.[k] || 0), 0);
  out.usage = { requests: calls.length, validated: calls.filter(c => c.validated).length, failed: calls.filter(c => !c.validated).length,
                missing_usage_calls: calls.filter(c => !c.usage).map(c => c.call), total_tokens_recorded: u('totalTokenCount'),
                prompt_tokens: u('promptTokenCount'), output_tokens: u('candidatesTokenCount'), thought_tokens: u('thoughtsTokenCount'),
                actual_models: [...new Set(calls.map(c => c.actual_model))] };
  dump(path.join(RUN, 'result.json'), out);
  summary[key] = out;
  const line = r => r.unavailable ? r.unavailable : `${r.frames}장(${r.frames_per_min}/분) | ` + r.scores.map(s => `±${s.tol} R ${(s.recall * 100).toFixed(1)} P ${(s.precision * 100).toFixed(1)}`).join(' | ') + ` | 예측 ${r.n_boundaries}`;
  console.log(`\n${key} (정답 경계 ${truth.length}) reproduces pilot: ${out.reproduces_pilot}`);
  for (const n of Object.keys(variants)) console.log(` real   ${n.padEnd(9)} ${line(out.real[n])}${out.real[n].new_frames !== undefined ? ` [재사용 ${out.real[n].reused_frames} + 새 ${out.real[n].new_frames}]` : ''}`);
  for (const n of Object.keys(variants)) console.log(` oracle ${n.padEnd(9)} ${line(out.oracle[n])}`);
  console.log(' overrides B', JSON.stringify(out.real.B.overrides), '| usage', JSON.stringify(out.usage));
  console.log(' new reads', JSON.stringify(out.new_frame_reads));
}
dump(path.join(HERE, 'runs', 'summary.json'), Object.fromEntries(Object.entries(summary).map(([k, v]) => [k, { real: Object.fromEntries(Object.entries(v.real).map(([n, r]) => [n, r.unavailable ? r : { frames: r.frames, scores: r.scores }])), usage: v.usage }])));
