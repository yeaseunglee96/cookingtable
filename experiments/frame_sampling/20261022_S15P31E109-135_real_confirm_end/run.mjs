// S15P31E109-135: run the new S2 procedure (confirm read + end read) with real Gemini reads on the two
// S15P31E109-100 videos. Times already read in S15P31E109-100 reuse that label; only new times are sent.
//   node run.mjs <bulgogi3|risotto2>     (repository root .env: GEMINI_API_KEY)
// The request is the pilot's own: prompt text copied from its stored request_manifest.json, same model,
// thinking level, temperature 0, 12 frames per call, JSON output. Answer labels never enter a request.
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import { fileURLToPath } from 'node:url';
import { replay } from './procedure.mjs';
import { grabFrames } from './grab.mjs';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(HERE, '../../..');
const CFG = JSON.parse(fs.readFileSync(path.join(HERE, 'config.json'), 'utf8'));
const PREV = path.join(ROOT, CFG.prev_dir);
const key = process.argv[2];
const V = CFG.videos[key];
if (!V) throw new Error('usage: node run.mjs <' + Object.keys(CFG.videos).join('|') + '>');
const prevCfg = JSON.parse(fs.readFileSync(path.join(PREV, V.prev_config), 'utf8'));
const RUN = path.join(HERE, 'runs', V.run_id);
const FRAMES = path.join(ROOT, V.frame_cache);
const sha = b => crypto.createHash('sha256').update(b).digest('hex');
const dump = (p, o) => { fs.mkdirSync(path.dirname(p), { recursive: true }); fs.writeFileSync(p, JSON.stringify(o, null, 2) + '\n'); };
const load = (p, d) => fs.existsSync(p) ? JSON.parse(fs.readFileSync(p, 'utf8')) : d;

const prevReads = load(path.join(PREV, 'runs', V.prev_run, 'reads.json'), {});
const prevPrompt = load(path.join(PREV, 'runs', V.prev_run, 'calls', '001', 'request_manifest.json')).prompt;
const NEW = path.join(RUN, 'new_reads.json');
const newReads = load(NEW, {});

function apiKey() {
  const t = fs.readFileSync(path.join(ROOT, '.env'), 'utf8');
  const m = t.match(/^\s*GEMINI_API_KEY\s*=\s*(\S+)/m);
  if (!m) throw new Error('GEMINI_API_KEY missing in .env');
  return m[1];
}

function callDirs() { const d = path.join(HERE, 'runs'); return Object.values(CFG.videos).flatMap(v => { const c = path.join(d, v.run_id, 'calls'); return fs.existsSync(c) ? fs.readdirSync(c).map(x => path.join(c, x)) : []; }); }
const usedTokens = () => callDirs().reduce((s, d) => s + (load(path.join(d, 'receipt.json'), {}).usage?.totalTokenCount || 0), 0);
const newFrames = () => Object.values(CFG.videos).reduce((s, v) => s + Object.keys(load(path.join(HERE, 'runs', v.run_id, 'new_reads.json'), {})).length, 0);

async function call(batch, idx, k) {
  const dir = path.join(RUN, 'calls', String(idx).padStart(3, '0'));
  if (fs.existsSync(dir)) throw new Error('call folder exists: ' + dir);
  const parts = [{ text: prevPrompt }], manifest = [];
  batch.forEach((t, i) => {
    const img = fs.readFileSync(path.join(FRAMES, `${t.toFixed(1)}.jpg`));
    parts.push({ text: `index=${i}; video_time_s=${t}` }, { inlineData: { mimeType: 'image/jpeg', data: img.toString('base64') } });
    manifest.push({ index: i, time_s: t, image_sha256: sha(img), image_bytes: img.length });
  });
  const cfg = { temperature: 0, maxOutputTokens: CFG.max_output_tokens, thinkingConfig: { thinkingLevel: 'MEDIUM' }, responseMimeType: 'application/json' };
  dump(path.join(dir, 'request_manifest.json'), { model: CFG.model, thinking_level: CFG.thinking_level, prompt: prevPrompt, generation_config: cfg, images: manifest });
  const started = Date.now();
  let body, status;
  try {
    const r = await fetch(`https://generativelanguage.googleapis.com/v1beta/models/${CFG.model}:generateContent`, {
      method: 'POST', headers: { 'x-goog-api-key': k, 'Content-Type': 'application/json' },
      body: JSON.stringify({ contents: [{ role: 'user', parts }], generationConfig: cfg }) });
    status = r.status; body = await r.json();
  } catch (err) { dump(path.join(dir, 'failure.json'), { error: String(err).replaceAll(k, '[redacted]') }); throw new Error('request failed, see failure.json'); }
  dump(path.join(dir, 'response.json'), body);
  const receipt = { requested_model: CFG.model, actual_model: body.modelVersion || null, thinking_level: CFG.thinking_level, http_status: status,
    elapsed_s: (Date.now() - started) / 1000, usage: body.usageMetadata || null, validated: false };
  dump(path.join(dir, 'receipt.json'), receipt);
  if (status !== 200) throw new Error('HTTP ' + status + ', see receipt');
  const text = (body.candidates || []).flatMap(c => c.content?.parts || []).filter(p => !p.thought).map(p => p.text || '').join('');
  const rows = JSON.parse(text).frames;
  if (rows.length !== batch.length || !rows.every(r => prevCfg.vocabulary.includes(r.label))) throw new Error('response shape mismatch, see response.json');
  if (!(receipt.actual_model || '').startsWith(CFG.model)) throw new Error('unexpected actual model: ' + receipt.actual_model);
  receipt.validated = true; dump(path.join(dir, 'receipt.json'), receipt);
  return rows.sort((a, b) => a.index - b.index).map(r => r.label);
}

const k = apiKey();
const log = load(path.join(RUN, 'rounds.json'), []);
for (let round = 1; round <= 40; round++) {
  const reads = { ...prevReads, ...newReads };
  // --both-sides: the two-sided confirm variant added after the first run (see README)
  const r = replay(reads, prevCfg.duration_s, { confirm: true, end: true, off: CFG.procedure.confirm_offset_s, bothSides: process.argv.includes('--both-sides') });
  if (!r.needed) { console.log(`${key}: done, visited ${r.visited.length}, new reads ${Object.keys(newReads).length}`); break; }
  const need = r.needed.filter(t => !(t in newReads));
  if (newFrames() + need.length > CFG.caps.max_new_frames_total) throw new Error('new-frame cap reached; stopping before reading ' + need.join(','));
  if (usedTokens() >= CFG.caps.max_new_tokens_total) throw new Error('token cap reached; stopping');
  await grabFrames(key, need.filter(t => !fs.existsSync(path.join(FRAMES, `${t.toFixed(1)}.jpg`))));
  for (let i = 0; i < need.length; i += CFG.batch_size) {
    const batch = need.slice(i, i + CFG.batch_size);
    const idx = (fs.existsSync(path.join(RUN, 'calls')) ? fs.readdirSync(path.join(RUN, 'calls')).length : 0) + 1;
    const labels = await call(batch, idx, k);
    batch.forEach((t, j) => { newReads[t] = labels[j]; });
    dump(NEW, newReads);
    log.push({ round, call: idx, times: batch, labels });
    dump(path.join(RUN, 'rounds.json'), log);
    console.log(`${key} round ${round} call ${idx}: ${batch.length} frames -> ${labels.join(', ')} | tokens so far ${usedTokens()}`);
  }
}
