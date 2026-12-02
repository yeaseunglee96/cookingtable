// S15P31E109-100 공통: 정답 시트 읽기, 고정 어휘, 경계 만들기, 채점.
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import { fileURLToPath } from 'node:url';

export const HERE = path.dirname(fileURLToPath(import.meta.url));
export const ROOT = path.resolve(HERE, '../../..');
// 실행별 설정: 기본 config.json(20261020_v1 불고기3), PILOT_CONFIG=config_v2.json 처럼 바꿔 다른 실행을 돌린다.
export const CONFIG = JSON.parse(fs.readFileSync(path.join(HERE, process.env.PILOT_CONFIG || 'config.json'), 'utf8'));
export const RUN = path.join(HERE, 'runs', CONFIG.run_id);
export const FRAMES = path.join(ROOT, CONFIG.frame_cache);
export const sha = b => crypto.createHash('sha256').update(b).digest('hex');
export const dump = (p, o) => { fs.mkdirSync(path.dirname(p), { recursive: true }); fs.writeFileSync(p, JSON.stringify(o, null, 2) + '\n'); };
export const load = (p, d) => fs.existsSync(p) ? JSON.parse(fs.readFileSync(p, 'utf8')) : d;

// 정답 시트 시각 표기: "1분8초", "50초", "1분 7~12" 등. README 규칙: 오른쪽에 분이 없으면 왼쪽 분을 이어받는다.
function parseTime(s, carryMin) {
  s = s.replace(/\s/g, '');
  const m = s.match(/^(?:(\d+)분)?(\d+)?초?$/);
  if (!m) throw new Error('시각 형식: ' + s);
  const min = m[1] !== undefined ? +m[1] : carryMin;
  return { t: min * 60 + (m[2] !== undefined ? +m[2] : 0), min };
}
export function readAnswers(file) {
  const rows = fs.readFileSync(file, 'utf8').replace(/^﻿/, '').trim().split(/\r?\n/).slice(1);
  return rows.map(line => {
    const i = line.lastIndexOf(',');
    const range = line.slice(0, i), label = line.slice(i + 1).trim();
    const [a, b] = range.split('~');
    const s = parseTime(a, 0), e = parseTime(b, s.min);
    return { start: s.t, end: e.t, label, category: category(label) };
  });
}
// 괄호 속 재료를 뺀 동작 범주. 예: "예열 (팬)" → 예열, "저어서 볶기(재료들)" → 저어서 볶기
// 띄어쓰기만 다른 표기("불끄기")는 어휘의 표기로 맞춘다.
export const category = label => {
  const c = label.replace(/\(.*?\)/g, '').replace(/\s+/g, ' ').trim();
  return CONFIG.vocabulary.find(v => v.replace(/\s/g, '') === c.replace(/\s/g, '')) || c;
};
export const truthAt = (ans, t) => (ans.find(r => t >= r.start && t < r.end) || ans.at(-1)).category;

// 1차 8초 격자, 이후 이웃 판독이 다르면 가운데를 1초 간격이 될 때까지 판독 (S15P31E109-95 권고에서 S1 안전망 제외).
export function nextTimes(reads, duration) {
  const ts = Object.keys(reads).map(Number).sort((a, b) => a - b);
  if (!ts.length) { const g = []; for (let t = 0; t < duration; t += CONFIG.base_interval_s) g.push(t); return g; }
  const out = [];
  for (let i = 1; i < ts.length; i++) {
    const a = ts[i - 1], b = ts[i];
    if (b - a > CONFIG.min_interval_s && usable(reads[a]) && usable(reads[b]) && reads[a] !== reads[b]) out.push(Math.floor((a + b) / 2));
  }
  return out.filter(t => !(t in reads));
}
const usable = c => c && c !== 'unknown';

// S4: 혼자 튀는 판독 무시(앞뒤가 같고 가운데만 다름) → 상태 변화마다 두 판독의 가운데를 경계, 간격을 불확실성 폭으로.
export function boundaries(reads, smooth = true) {
  let pts = Object.entries(reads).map(([t, c]) => [+t, c]).filter(([, c]) => usable(c)).sort((a, b) => a[0] - b[0]);
  if (smooth) pts = pts.filter((p, i) => !(i > 0 && i < pts.length - 1 && pts[i - 1][1] === pts[i + 1][1] && p[1] !== pts[i - 1][1]));
  const out = [];
  for (let i = 1; i < pts.length; i++) if (pts[i][1] !== pts[i - 1][1]) out.push({ t: (pts[i][0] + pts[i - 1][0]) / 2, width: pts[i][0] - pts[i - 1][0], from: pts[i - 1][1], to: pts[i][1] });
  return out;
}

// 1차원 최대 일대일 매칭(정렬 후 탐욕 매칭은 1차원 허용오차 매칭에서 최대 개수를 준다).
export function score(truth, pred, tol) {
  const P = pred.map(p => p.t).sort((a, b) => a - b), used = new Array(P.length).fill(false);
  let tp = 0, err = 0;
  for (const g of [...truth].sort((a, b) => a - b)) {
    const j = P.findIndex((p, k) => !used[k] && Math.abs(p - g) <= tol);
    if (j >= 0) { used[j] = true; tp++; err += Math.abs(P[j] - g); }
  }
  return { tol, tp, n_truth: truth.length, n_pred: P.length, recall: tp / truth.length, precision: P.length ? tp / P.length : 0, mean_error_s: tp ? err / tp : null };
}
