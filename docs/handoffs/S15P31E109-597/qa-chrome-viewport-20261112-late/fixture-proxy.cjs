const http = require('http');
const crypto = require('crypto');
const steps = [
  { label: '재료 씻기', start: 0, end: 10 },
  { label: '팬에 볶기', start: 10, end: 20 },
  { label: '접시에 담기', start: 20, end: 30 },
];
const csp = "default-src 'self' data: blob:; connect-src 'self'; script-src 'self' 'unsafe-inline' 'unsafe-eval'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; media-src 'self' blob:; font-src 'self' data:";
http.createServer((req, res) => {
  if (req.url === '/fixture') {
    const id = `qa597-${crypto.randomUUID()}`;
    const draft = JSON.stringify({
      rec: { id, dish: '합성 검수', date: '2026-11-12', duration: 30,
        steps, firstSteps: steps, origin: 'read', readId: id, train: false,
        mark: false, mime: 'video/mp4' },
      uri: 'http://127.0.0.1:19077/fake.mp4', at: new Date().toISOString(),
    });
    res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8', 'Cache-Control': 'no-store', 'Content-Security-Policy': csp });
    return res.end(`<script>localStorage.setItem('cooking-app-draft-v1',${JSON.stringify(draft)});location.href='/result';</script>`);
  }
  if (req.url.startsWith('/api/') || req.url === '/fake.mp4') {
    res.writeHead(404, { 'Cache-Control': 'no-store' }); return res.end();
  }
  const upstream = http.request({ hostname: 'localhost', port: 19076, path: req.url,
    method: req.method, headers: { ...req.headers, host: 'localhost:19076', 'accept-encoding': 'identity' } }, response => {
    const headers = { ...response.headers, 'Content-Security-Policy': csp, 'Cache-Control': 'no-store' };
    res.writeHead(response.statusCode, headers); response.pipe(res);
  });
  upstream.on('error', () => { res.writeHead(502); res.end(); }); req.pipe(upstream);
}).listen(19077, '127.0.0.1', () => console.log('QA597_FIXTURE=http://127.0.0.1:19077/fixture'));
