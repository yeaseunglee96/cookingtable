// S15P31E109-135 new S2 procedure on integer seconds: the S15P31E109-100 adaptive procedure plus
//   end read  : one first-round read at floor(duration - 0.5)                      (S15P31E109-132)
//   confirm   : a usable read that differs from both usable neighbours, which agree, is re-checked
//               1 s away before anything is split around it; if the probe agrees with a neighbour the
//               odd read is treated as a misread                                    (S15P31E109-124)
// Pure functions: given what has been read so far, return the next times to read and the effective states.
export const usable = c => c && c !== 'unknown';

// replay the procedure over a read map. need(t) is called for times not in `reads`; returns
// { needed: [...] } when reads are missing, else { visited, eff } with the final effective states.
// bothSides: probe x-1 and x+1 and call x a misread only if both agree with the neighbours (post-hoc variant,
// added after the one-sided rule erased real short steps; scored with the oracle only, no real reads).
export function replay(reads, duration, { confirm = true, end = true, base = 8, min = 1, off = 1, bothSides = false } = {}) {
  if (bothSides) return replayBoth(reads, duration, { confirm, end, base, min, off });
  const visited = new Set();
  for (let t = 0; t < duration; t += base) visited.add(t);
  if (end) visited.add(Math.floor(duration - 0.5));
  const override = {}, probed = new Set();
  for (let guard = 0; guard < 200; guard++) {
    const missing = [...visited].filter(t => !(t in reads));
    if (missing.length) return { needed: missing.sort((a, b) => a - b) };
    const eff = t => override[t] ?? reads[t];
    const pts = [...visited].filter(t => usable(eff(t))).sort((a, b) => a - b);
    // 1) confirm odd reads first (as in the simulation, before splitting around them)
    let added = false;
    if (confirm) {
      for (let i = 1; i < pts.length - 1; i++) {
        const a = pts[i - 1], x = pts[i], b = pts[i + 1];
        if (probed.has(x) || !(eff(a) === eff(b) && eff(x) !== eff(a))) continue;
        let p = x + off < b ? x + off : x - off > a ? x - off : null;
        probed.add(x);
        if (p === null) continue;
        if (!visited.has(p)) { visited.add(p); added = true; continue; }
        if (p in reads && usable(reads[p]) && reads[p] !== eff(x) && (reads[p] === eff(a) || reads[p] === eff(b))) override[x] = reads[p];
      }
      // probes that were just read resolve on the next pass
      for (const x of probed) {
        if (x in override) continue;
        const i = pts.indexOf(x); if (i <= 0 || i >= pts.length - 1) continue;
        const a = pts[i - 1], b = pts[i + 1];
        for (const p of [x + off, x - off]) if (visited.has(p) && p in reads && usable(reads[p]) && reads[p] !== eff(x) && (reads[p] === eff(a) || reads[p] === eff(b))) { override[x] = reads[p]; break; }
      }
      if (added) continue;
    }
    // 2) bisect differing neighbours (S15P31E109-100 rule, on effective states)
    const pts2 = [...visited].filter(t => usable(eff(t))).sort((a, b) => a - b);
    for (let i = 1; i < pts2.length; i++) {
      const a = pts2[i - 1], b = pts2[i];
      if (b - a > min && eff(a) !== eff(b)) { const m = Math.floor((a + b) / 2); if (!visited.has(m)) { visited.add(m); added = true; } }
    }
    if (!added) {
      const effective = {};
      for (const t of visited) effective[t] = eff(t);
      return { visited: [...visited].sort((a, b) => a - b), eff: effective, overrides: override };
    }
  }
  throw new Error('procedure did not converge');
}

function replayBoth(reads, duration, { confirm, end, base, min, off }) {
  const visited = new Set();
  for (let t = 0; t < duration; t += base) visited.add(t);
  if (end) visited.add(Math.floor(duration - 0.5));
  const override = {}, decided = new Set();
  for (let guard = 0; guard < 200; guard++) {
    const missing = [...visited].filter(t => !(t in reads));
    if (missing.length) return { needed: missing.sort((a, b) => a - b) };
    const eff = t => override[t] ?? reads[t];
    const pts = [...visited].filter(t => usable(eff(t))).sort((a, b) => a - b);
    let added = false;
    if (confirm) {
      for (let i = 1; i < pts.length - 1; i++) {
        const a = pts[i - 1], x = pts[i], b = pts[i + 1];
        if (decided.has(x) || !(eff(a) === eff(b) && eff(x) !== eff(a))) continue;
        const probes = [x - off, x + off].filter(p => p > a && p < b);
        const need = probes.filter(p => !visited.has(p));
        if (need.length) { need.forEach(p => visited.add(p)); added = true; continue; }
        decided.add(x);
        if (probes.length === 2 && probes.every(p => usable(reads[p]) && reads[p] === eff(a))) override[x] = eff(a);
      }
      if (added) continue;
    }
    const pts2 = [...visited].filter(t => usable(eff(t))).sort((a, b) => a - b);
    for (let i = 1; i < pts2.length; i++) {
      const a = pts2[i - 1], b = pts2[i];
      if (b - a > min && eff(a) !== eff(b)) { const m = Math.floor((a + b) / 2); if (!visited.has(m)) { visited.add(m); added = true; } }
    }
    if (!added) {
      const effective = {};
      for (const t of visited) effective[t] = eff(t);
      return { visited: [...visited].sort((a, b) => a - b), eff: effective, overrides: override };
    }
  }
  throw new Error('procedure did not converge');
}
