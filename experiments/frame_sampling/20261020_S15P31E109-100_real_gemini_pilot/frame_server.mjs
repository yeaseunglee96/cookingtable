// 설치 없이 프레임 추출: 브라우저가 원본 영상을 재생해 지정 시각 프레임을 캔버스로 떠서 이 서버에 저장한다.
// 사용: node frame_server.mjs  → 브라우저에서 http://localhost:5531 을 열고 page의 grab(times) 호출
import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import { ROOT, CONFIG, FRAMES } from './common.mjs';

const VIDEO = path.join(ROOT, CONFIG.video_path);
fs.mkdirSync(FRAMES, { recursive: true });
const page = `<!doctype html><meta charset=utf-8><title>frame grab</title>
<video id=v src="/video" muted preload=auto style="max-width:480px"></video><pre id=log></pre>
<script>
const v=document.getElementById('v'),log=document.getElementById('log');
const seek=t=>new Promise(r=>{v.addEventListener('seeked',r,{once:true});v.currentTime=t});
window.grab=async times=>{await new Promise(r=>v.readyState>=1?r():v.addEventListener('loadedmetadata',r,{once:true}));
 const s=${CONFIG.frame_max_side_px}/Math.max(v.videoWidth,v.videoHeight),c=document.createElement('canvas');c.width=Math.round(v.videoWidth*s);c.height=Math.round(v.videoHeight*s);
 const out=[];for(const t of times){await seek(t);c.getContext('2d').drawImage(v,0,0,c.width,c.height);
  const b=await new Promise(r=>c.toBlob(r,'image/jpeg',${CONFIG.jpeg_quality}));const res=await fetch('/frame?t='+t,{method:'POST',body:b});out.push([t,res.status]);log.textContent+=t+' ';}
 return {w:c.width,h:c.height,duration:v.duration,saved:out.filter(x=>x[1]===200).length,total:times.length};};
</script>`;

http.createServer((req, res) => {
  const u = new URL(req.url, 'http://x');
  if (u.pathname === '/') { res.setHeader('content-type', 'text/html; charset=utf-8'); return res.end(page); }
  if (u.pathname === '/video') {
    const size = fs.statSync(VIDEO).size, m = /bytes=(\d+)-(\d*)/.exec(req.headers.range || '');
    if (!m) { res.writeHead(200, { 'content-type': 'video/mp4', 'content-length': size, 'accept-ranges': 'bytes' }); return fs.createReadStream(VIDEO).pipe(res); }
    const a = +m[1], b = m[2] ? +m[2] : Math.min(a + 8e6, size - 1);
    res.writeHead(206, { 'content-type': 'video/mp4', 'content-range': `bytes ${a}-${b}/${size}`, 'content-length': b - a + 1, 'accept-ranges': 'bytes' });
    return fs.createReadStream(VIDEO, { start: a, end: b }).pipe(res);
  }
  if (u.pathname === '/frame' && req.method === 'POST') {
    const t = Number(u.searchParams.get('t')); const chunks = [];
    req.on('data', c => chunks.push(c)); req.on('end', () => { fs.writeFileSync(path.join(FRAMES, `${t.toFixed(1)}.jpg`), Buffer.concat(chunks)); res.end('ok'); });
    return;
  }
  res.statusCode = 404; res.end();
}).listen(5531, () => console.log('frame server on 5531'));
