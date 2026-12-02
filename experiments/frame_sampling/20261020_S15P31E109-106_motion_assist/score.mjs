// S15P31E109-100의 실제 판독 라벨을 움직임량으로 보정하고, 같은 판독 시각·같은 정답으로 보정 전후를 채점한다.
// 모델 호출 없음. 채점 함수(정답 읽기·경계·일대일 매칭)는 S15P31E109-100 common.mjs를 그대로 쓴다.
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(HERE, '../../..');
const CONFIG = JSON.parse(fs.readFileSync(path.join(HERE, 'config.json'), 'utf8'));
const SRC = path.join(ROOT, CONFIG.source_experiment);
const RUN = path.join(HERE, 'runs', CONFIG.run_id);
const PAIRS = CONFIG.pairs, STIR = new Set(PAIRS.map(p => p[1])), NOSTIR = new Set(PAIRS.map(p => p[0]));
const applicable = l => STIR.has(l) || NOSTIR.has(l);
const correct = (l, m, th) => { const p = PAIRS.find(p => p.includes(l)); return m >= th ? p[1] : p[0]; };

// 영상마다 -100 설정으로 common.mjs를 따로 불러온다(설정은 불러올 때 환경변수로 정해진다).
async function loadVideo(v) {
  process.env.PILOT_CONFIG = v.pilot_config;
  const C = await import(pathToFileURL(path.join(SRC, 'common.mjs')).href + '?cfg=' + v.pilot_config);
  const pc = JSON.parse(fs.readFileSync(path.join(SRC, v.pilot_config), 'utf8'));
  const res = JSON.parse(fs.readFileSync(path.join(SRC, 'runs', v.pilot_run, 'result.json'), 'utf8'));
  const motion = JSON.parse(fs.readFileSync(path.join(RUN, `motion_${v.key}.json`), 'utf8'));
  const by = Object.fromEntries(motion.rows.map(r => [r.t, r]));
  const ans = C.readAnswers(path.join(ROOT, pc.answers_local));
  return { ...v, C, truthB: ans.slice(1).map(r => r.start), truthKind: ans.slice(1).map((r, i) => `${ans[i].category}→${r.category}`), frames: res.frames.map(f => ({ ...f, m: by[f.t] })), seek_fallbacks: motion.seek_fallbacks };
}

const acc = fr => fr.filter(f => f.read === f.truth).length;
const relabel = (fr, region, th) => fr.map(f => applicable(f.read) ? { ...f, read: correct(f.read, f.m[region], th) } : f);
// 선택 영상의 해당 프레임 정확도가 최대인 θ (동률이면 가장 작은 값). 후보는 인접 측정값의 가운데.
function pickTheta(fr, region) {
  const vals = [...new Set(fr.filter(f => applicable(f.read)).map(f => f.m[region]))].sort((a, b) => a - b);
  const cands = [-Infinity, ...vals.slice(1).map((x, i) => (x + vals[i]) / 2), Infinity];
  let best = null;
  for (const th of cands) { const a = acc(relabel(fr, region, th)); if (!best || a > best.correct) best = { theta: th, correct: a }; }
  return best;
}
// 정답이 젓는 쪽인 프레임이 젓지 않는 쪽보다 움직임량이 클 확률(AUC). 판독이 해당 쌍인 프레임만.
function auc(fr, region) {
  const s = fr.filter(f => applicable(f.read) && STIR.has(f.truth)).map(f => f.m[region]);
  const n = fr.filter(f => applicable(f.read) && NOSTIR.has(f.truth)).map(f => f.m[region]);
  let w = 0; for (const a of s) for (const b of n) w += a > b ? 1 : a === b ? 0.5 : 0;
  return { n_stir: s.length, n_nostir: n.length, auc: s.length && n.length ? w / (s.length * n.length) : null };
}
const reads = fr => Object.fromEntries(fr.map(f => [f.t, f.read]));
const evalB = (V, fr) => { const b = V.C.boundaries(reads(fr), true); return { n_pred: b.length, scores: CONFIG.tolerances_s.map(t => V.C.score(V.truthB, b, t)) }; };
const summary = (V, fr) => ({ frame_correct: acc(fr), frames: fr.length, applicable_correct: acc(fr.filter(f => applicable(f.read))), boundaries: evalB(V, fr) });
// ±tol에서 짝지어진 정답 경계 번호 (common.mjs score와 같은 정렬 후 탐욕 매칭)
function matched(V, fr, tol) {
  const P = V.C.boundaries(reads(fr), true).map(p => p.t).sort((a, b) => a - b), used = P.map(() => false), out = new Set();
  V.truthB.map((g, i) => [g, i]).sort((a, b) => a[0] - b[0]).forEach(([g, i]) => { const j = P.findIndex((p, k) => !used[k] && Math.abs(p - g) <= tol); if (j >= 0) { used[j] = true; out.add(i); } });
  return out;
}
const diff = (V, a, b, tol) => { const A = matched(V, a, tol), B = matched(V, b, tol), d = s => [...s].map(i => ({ t: V.truthB[i], kind: V.truthKind[i] })); return { lost: d([...A].filter(i => !B.has(i))), gained: d([...B].filter(i => !A.has(i))) }; };

const vids = [];
for (const v of CONFIG.videos) vids.push(await loadVideo(v));
const result = { jira: CONFIG.jira, run_id: CONFIG.run_id, model_calls: 0, primary_region: CONFIG.motion.primary_region, videos: {} };
for (const V of vids) {
  const other = vids.find(x => x !== V);
  const out = { seek_fallbacks: V.seek_fallbacks, applicable_frames: V.frames.filter(f => applicable(f.read)).length, before: summary(V, V.frames), regions: {} };
  for (const region of Object.keys(CONFIG.motion.regions)) {
    const cross = pickTheta(other.frames, region), self = pickTheta(V.frames, region);
    out.regions[region] = {
      separability: auc(V.frames, region),
      cross: { theta: cross.theta, chosen_on: other.key, ...summary(V, relabel(V.frames, region, cross.theta)), changed_frames: relabel(V.frames, region, cross.theta).filter((f, i) => f.read !== V.frames[i].read).map(f => ({ t: f.t, to: f.read, truth: f.truth })), boundary_change_5s: diff(V, V.frames, relabel(V.frames, region, cross.theta), 5) },
      self_optimistic: { theta: self.theta, chosen_on: V.key, ...summary(V, relabel(V.frames, region, self.theta)) }
    };
  }
  result.videos[V.key] = out;
}
fs.writeFileSync(path.join(RUN, 'result.json'), JSON.stringify(result, null, 2) + '\n');

const pct = x => (x * 100).toFixed(1) + '%';
const line = s => `프레임 ${s.frame_correct}/${s.frames} (해당 ${s.applicable_correct}) | ` + s.boundaries.scores.map(x => `±${x.tol} R ${pct(x.recall)} P ${pct(x.precision)}`).join(' | ') + ` | 오차 ${s.boundaries.scores.at(-1).mean_error_s?.toFixed(2)}초`;
for (const [k, o] of Object.entries(result.videos)) {
  console.log(`\n[${k}] 해당 프레임 ${o.applicable_frames}, seek_fallbacks ${o.seek_fallbacks}`);
  console.log('  보정 전        :', line(o.before));
  for (const [r, x] of Object.entries(o.regions)) {
    console.log(`  ${r} AUC ${x.separability.auc?.toFixed(3)} (젓기 ${x.separability.n_stir}/아님 ${x.separability.n_nostir})`);
    console.log(`  ${r} 교차 θ=${x.cross.theta.toFixed(2)}:`, line(x.cross));
    console.log(`  ${r} 자기 θ=${x.self_optimistic.theta.toFixed(2)}(상한):`, line(x.self_optimistic));
  }
}
