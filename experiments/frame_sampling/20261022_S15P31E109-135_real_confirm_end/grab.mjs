// Extract frames with the S15P31E109-100 extractor unchanged (frame_server.mjs: the browser seeks the original
// video and saves a canvas JPEG at the pilot's size and quality), driven headless through Chrome DevTools.
//   grabFrames(videoKey, times) -> number of frames saved into the run's frame cache
import fs from 'node:fs';
import path from 'node:path';
import { spawn } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(HERE, '../../..');
const CFG = JSON.parse(fs.readFileSync(path.join(HERE, 'config.json'), 'utf8'));
const PREV = path.join(ROOT, CFG.prev_dir);
const EDGE = 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe';
const sleep = ms => new Promise(r => setTimeout(r, ms));

export async function grabFrames(key, times) {
  const v = CFG.videos[key];
  // the pilot's own config with only the frame cache moved to this experiment's tmp folder
  const prevCfg = JSON.parse(fs.readFileSync(path.join(PREV, v.prev_config), 'utf8'));
  const cfgPath = path.join(HERE, 'runs', v.run_id, 'frame_server_config.json');
  fs.mkdirSync(path.dirname(cfgPath), { recursive: true });
  fs.writeFileSync(cfgPath, JSON.stringify({ ...prevCfg, frame_cache: v.frame_cache }, null, 2) + '\n');
  const server = spawn(process.execPath, [path.join(PREV, 'frame_server.mjs')], {
    env: { ...process.env, PILOT_CONFIG: path.relative(PREV, cfgPath) }, stdio: 'ignore' });
  const profile = path.join(ROOT, 'tmp/pilot132/edge_profile');
  const edge = spawn(EDGE, ['--headless=new', '--disable-gpu', '--mute-audio', '--autoplay-policy=no-user-gesture-required',
    '--remote-debugging-port=9333', `--user-data-dir=${profile}`, 'http://localhost:5531/'], { stdio: 'ignore' });
  try {
    let target;
    for (let i = 0; i < 60 && !target; i++) {
      await sleep(500);
      try { target = (await (await fetch('http://127.0.0.1:9333/json/list')).json()).find(t => t.url.startsWith('http://localhost:5531')); } catch {}
    }
    if (!target) throw new Error('headless Edge did not open the frame page');
    const ws = new WebSocket(target.webSocketDebuggerUrl);
    await new Promise((ok, bad) => { ws.onopen = ok; ws.onerror = bad; });
    let id = 0;
    const send = (method, params) => new Promise((ok, bad) => {
      const my = ++id;
      ws.onmessage = m => { const d = JSON.parse(m.data); if (d.id === my) d.error || d.result?.exceptionDetails ? bad(new Error(JSON.stringify(d.error || d.result.exceptionDetails).slice(0, 300))) : ok(d.result); };
      ws.send(JSON.stringify({ id: my, method, params }));
    });
    // the page may have opened before the server listened: reload until grab() exists
    for (let i = 0; ; i++) {
      const r = await send('Runtime.evaluate', { expression: 'typeof grab', returnByValue: true });
      if (r.result.value === 'function') break;
      if (i > 40) throw new Error('frame page did not load');
      if (i % 4 === 3) await send('Page.reload', {});
      await sleep(500);
    }
    const result = (await send('Runtime.evaluate', { expression: `grab(${JSON.stringify(times)})`, awaitPromise: true, returnByValue: true })).result.value;
    ws.close();
    const dir = path.join(ROOT, v.frame_cache);
    const missing = times.filter(t => !fs.existsSync(path.join(dir, `${t.toFixed(1)}.jpg`)));
    if (missing.length) throw new Error('frames not saved: ' + missing.join(','));
    return result;
  } finally {
    edge.kill(); server.kill();
  }
}
