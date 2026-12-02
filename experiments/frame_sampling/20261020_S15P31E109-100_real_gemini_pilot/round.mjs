// 사용:
//   node round.mjs plan   → 다음에 판독할 시각을 runs/<id>/needed.json 에 쓴다 (프레임은 frame_server 로 추출)
//   node round.mjs read   → needed.json 시각을 Gemini로 판독해 reads.json 에 더한다 (상한 초과 시 멈춤)
// 정답 라벨은 판독 요청에 들어가지 않는다.
import fs from 'node:fs';
import path from 'node:path';
import { ROOT, CONFIG, RUN, FRAMES, dump, load, sha, nextTimes } from './common.mjs';

const READS = path.join(RUN, 'reads.json'), NEEDED = path.join(RUN, 'needed.json'), LEDGER = path.join(RUN, 'calls.json');
const PROMPT = `You see numbered frames from a cooking video (a pan on a stove, viewed from above).
Classify EACH frame independently into exactly one of these Korean action labels:
- "불 켜기": a hand is turning the stove on.
- "예열": the pan is heating with nothing in it, or with only oil; no ingredient.
- "투입": an ingredient, oil, sauce or seasoning is visibly being put into the pan at this moment.
- "볶기": ingredients are in the pan and cooking, but no utensil is moving them in this frame.
- "저어서 볶기": a utensil is stirring or mixing the ingredients in the pan.
- "뒤집기": a utensil is lifting and flipping the ingredients.
- "흔들기": the pan itself is being shaken or tossed.
- "불 끄기": a hand is turning the stove off.
- "식히기": the stove is off and the food is left in the pan.
- "unknown": not enough visible evidence.
Use only what is visible in the frame, not an assumed recipe order.
Return JSON only: {"frames":[{"index":0,"label":"예열"}]} with exactly one entry per input index.`;
// 20261020_v2부터는 설정의 label_definitions로 프롬프트를 만든다(어휘 추가). v1 프롬프트는 위 문자열 그대로다.
const prompt = () => !CONFIG.label_definitions ? PROMPT : [
  'You see numbered frames from a cooking video (a pan or pot on a stove, viewed from above).',
  'Classify EACH frame independently into exactly one of these Korean action labels:',
  ...Object.entries(CONFIG.label_definitions).map(([k, v]) => `- "${k}": ${v}`),
  'Use only what is visible in the frame, not an assumed recipe order.',
  'Return JSON only: {"frames":[{"index":0,"label":"예열"}]} with exactly one entry per input index.'].join('\n');

function env() {
  const t = fs.readFileSync(path.join(ROOT, '.env'), 'utf8'), e = {};
  for (const l of t.split(/\r?\n/)) { const m = l.match(/^\s*([A-Z_]+)\s*=\s*(.*)$/); if (m) e[m[1]] = m[2].trim(); }
  if (e.GEMINI_MODEL !== CONFIG.model || e.GEMINI_THINKING_LEVEL !== CONFIG.thinking_level) throw new Error('모델 설정이 팀 규칙과 다름; 대체 모델 사용 안 함');
  if (!e.GEMINI_API_KEY) throw new Error('GEMINI_API_KEY 없음');
  return e;
}

async function call(batch, idx, e) {
  const dir = path.join(RUN, 'calls', String(idx).padStart(3, '0'));
  if (fs.existsSync(dir)) throw new Error('이미 있는 호출 폴더: ' + dir);
  const parts = [{ text: prompt() }], manifest = [];
  batch.forEach((t, i) => {
    const img = fs.readFileSync(path.join(FRAMES, `${t.toFixed(1)}.jpg`));
    parts.push({ text: `index=${i}; video_time_s=${t}` }, { inlineData: { mimeType: 'image/jpeg', data: img.toString('base64') } });
    manifest.push({ index: i, time_s: t, image_sha256: sha(img), image_bytes: img.length });
  });
  // 호출 001–008은 4096. 008이 thinking 3,929토큰으로 MAX_TOKENS에 잘려 009부터 8192 (같은 모델, 실패 기록 보존).
  const cfg = { temperature: 0, maxOutputTokens: CONFIG.max_output_tokens || (idx >= 9 ? 8192 : 4096), thinkingConfig: { thinkingLevel: 'MEDIUM' }, responseMimeType: 'application/json' };
  dump(path.join(dir, 'request_manifest.json'), { model: CONFIG.model, thinking_level: CONFIG.thinking_level, prompt: prompt(), generation_config: cfg, images: manifest });
  const started = Date.now();
  let body, status;
  try {
    const r = await fetch(`https://generativelanguage.googleapis.com/v1beta/models/${CONFIG.model}:generateContent`, {
      method: 'POST', headers: { 'x-goog-api-key': e.GEMINI_API_KEY, 'Content-Type': 'application/json' },
      body: JSON.stringify({ contents: [{ role: 'user', parts }], generationConfig: cfg }) });
    status = r.status; body = await r.json();
  } catch (err) { dump(path.join(dir, 'failure.json'), { error: String(err).replaceAll(e.GEMINI_API_KEY, '[redacted]') }); throw new Error('요청 실패, failure.json 참고'); }
  dump(path.join(dir, 'response.json'), body);
  const receipt = { requested_model: CONFIG.model, actual_model: body.modelVersion || null, thinking_level: CONFIG.thinking_level, http_status: status, elapsed_s: (Date.now() - started) / 1000, usage: body.usageMetadata || null, validated: false };
  dump(path.join(dir, 'receipt.json'), receipt);
  if (status !== 200) throw new Error('HTTP ' + status + ', receipt 참고');
  const text = (body.candidates || []).flatMap(c => c.content?.parts || []).filter(p => !p.thought).map(p => p.text || '').join('');
  const rows = JSON.parse(text).frames;
  if (rows.length !== batch.length || !rows.every(r => CONFIG.vocabulary.includes(r.label))) throw new Error('응답 형식 불일치, response.json 참고');
  if (!(receipt.actual_model || '').startsWith(CONFIG.model)) throw new Error('예상과 다른 실제 모델: ' + receipt.actual_model);
  receipt.validated = true; dump(path.join(dir, 'receipt.json'), receipt);
  return { labels: rows.sort((a, b) => a.index - b.index).map(r => r.label), receipt };
}

const mode = process.argv[2];
const reads = load(READS, {}), ledger = load(LEDGER, []);
if (mode === 'plan') {
  const need = nextTimes(reads, CONFIG.duration_s);
  dump(NEEDED, need);
  console.log(JSON.stringify({ already_read: Object.keys(reads).length, next: need.length, times: need }));
} else if (mode === 'read') {
  const e = env(), need = load(NEEDED, []).filter(t => !(t in reads));
  const missing = need.filter(t => !fs.existsSync(path.join(FRAMES, `${t.toFixed(1)}.jpg`)));
  if (missing.length) throw new Error('프레임 없음: ' + missing.join(','));
  // 실패한 호출도 사용량에 포함한다(receipt.json 기준). 사용량이 없는 실패는 따로 센다.
  const callDirs = () => fs.existsSync(path.join(RUN, 'calls')) ? fs.readdirSync(path.join(RUN, 'calls')) : [];
  const used = () => callDirs().reduce((s, d) => s + (load(path.join(RUN, 'calls', d, 'receipt.json'), {}).usage?.totalTokenCount || 0), 0);
  for (let i = 0; i < need.length; i += CONFIG.batch_size) {
    const batch = need.slice(i, i + CONFIG.batch_size);
    if (Object.keys(reads).length + batch.length > CONFIG.max_frames) { console.log('프레임 상한 도달, 중단'); break; }
    if (used() >= CONFIG.max_total_tokens) { console.log('토큰 상한 도달, 중단'); break; }
    const index = callDirs().length + 1;
    const { labels, receipt } = await call(batch, index, e);
    batch.forEach((t, k) => { reads[t] = labels[k]; });
    ledger.push({ index, times: batch, usage: receipt.usage, actual_model: receipt.actual_model, elapsed_s: receipt.elapsed_s });
    dump(READS, reads); dump(LEDGER, ledger);
    console.log(`call ${ledger.length}: ${batch.length} frames, tokens ${receipt.usage?.totalTokenCount}, total ${used()}`);
  }
} else console.log('plan | read');
