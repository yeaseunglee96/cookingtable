// 설치 없이 움직임량 측정: 브라우저가 원본 영상을 판독 시각 t의 t−0.5, t, t+0.5초로 옮겨 가며
// 가로 160px 흑백으로 떠서 인접 두 쌍의 평균 절대 차이(0–255)를 계산하고 이 서버에 저장한다.
// 사용: node motion_server.mjs → 브라우저에서 http://localhost:5532 를 열고 measure('bulgogi3') 호출
import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(HERE, '../../..');
const CONFIG = JSON.parse(fs.readFileSync(path.join(HERE, 'config.json'), 'utf8'));
const SRC = path.join(ROOT, CONFIG.source_experiment);
const RUN = path.join(HERE, 'runs', CONFIG.run_id);
fs.mkdirSync(RUN, { recursive: true });

// 영상별 원본 경로와 판독 시각은 S15P31E109-100의 설정·판독 기록에서 그대로 가져온다.
const videos = Object.fromEntries(CONFIG.videos.map(v => {
  const pc = JSON.parse(fs.readFileSync(path.join(SRC, v.pilot_config), 'utf8'));
  const reads = JSON.parse(fs.readFileSync(path.join(SRC, 'runs', v.pilot_run, 'reads.json'), 'utf8'));
  return [v.key, { file: path.join(ROOT, pc.video_path), frames: path.join(ROOT, pc.frame_cache), duration: pc.duration_s, times: Object.keys(reads).map(Number).sort((a, b) => a - b) }];
}));

const page = `<!doctype html><meta charset=utf-8><title>motion</title>
<video id=v muted preload=auto style="max-width:320px"></video><pre id=log></pre>
<script>
const M=${JSON.stringify(CONFIG.motion)}, V=${JSON.stringify(Object.fromEntries(Object.entries(videos).map(([k, v]) => [k, { duration: v.duration, times: v.times }])))};
const v=document.getElementById('v'),log=document.getElementById('log');
// seeked 직후에는 이전 프레임이 그려질 수 있다(첫 측정 두 번의 값이 최대 10 차이, runs/20261020_v0_unstable_seek).
// 그래서 40ms 간격으로 떠서 연속 두 번이 픽셀 단위로 같아질 때 쓴다. 20번 안에 같아지지 않으면 fallbacks로 센다.
let fallbacks=0;
const seek=t=>new Promise(r=>{v.addEventListener('seeked',r,{once:true});v.currentTime=t});
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
let c,g;
const draw=()=>{g.drawImage(v,0,0,c.width,c.height);return g.getImageData(0,0,c.width,c.height).data;};
const same=(a,b)=>{for(let i=0;i<a.length;i++)if(a[i]!==b[i])return false;return true;};
const gray=async t=>{await seek(t);let prev=draw(),d=null;
 for(let k=0;k<20;k++){await sleep(40);d=draw();if(same(prev,d))break;prev=d;if(k===19)fallbacks++;}
 const o=new Float32Array(c.width*c.height);
 for(let i=0;i<o.length;i++)o[i]=0.299*d[4*i]+0.587*d[4*i+1]+0.114*d[4*i+2];return o;};
const mad=(a,b,[x0,y0,x1,y1])=>{const W=c.width,H=c.height;let s=0,n=0;
 for(let y=Math.floor(y0*H);y<Math.floor(y1*H);y++)for(let x=Math.floor(x0*W);x<Math.floor(x1*W);x++){s+=Math.abs(a[y*W+x]-b[y*W+x]);n++;}return s/n;};
window.measure=async key=>{const info=V[key];fallbacks=0;v.src='/video?k='+key;
 await new Promise(r=>v.addEventListener('loadedmetadata',r,{once:true}));
 c=document.createElement('canvas');c.width=M.width_px;c.height=Math.round(M.width_px*v.videoHeight/v.videoWidth);g=c.getContext('2d',{willReadFrequently:true});
 const rows=[];
 for(const t of info.times){
  const ts=[t-M.offset_s,t,t+M.offset_s].filter(x=>x>=0&&x<=v.duration-0.05),fr=[];
  for(const x of ts)fr.push(await gray(x));
  const row={t,sample_times:ts};
  for(const [name,box] of Object.entries(M.regions)){const ds=[];for(let i=1;i<fr.length;i++)ds.push(mad(fr[i-1],fr[i],box));row[name]=ds.reduce((a,b)=>a+b,0)/ds.length;row[name+'_pairs']=ds;}
  rows.push(row);log.textContent=key+' '+rows.length+'/'+info.times.length;}
 const res=await fetch('/result?k='+key,{method:'POST',body:JSON.stringify({key,width:c.width,height:c.height,video_duration:v.duration,seek_fallbacks:fallbacks,rows})});
 return {key,n:rows.length,fallbacks,status:res.status};};
// -100에서 Gemini에 보낸 캐시 프레임이 해당 시각의 프레임이 맞는지 검산: 같은 시각을 안정화해 다시 떠서 160px 흑백 차이를 잰다.
window.checkCached=async key=>{const info=V[key];fallbacks=0;v.src='/video?k='+key;
 await new Promise(r=>v.addEventListener('loadedmetadata',r,{once:true}));
 c=document.createElement('canvas');c.width=M.width_px;c.height=Math.round(M.width_px*v.videoHeight/v.videoWidth);g=c.getContext('2d',{willReadFrequently:true});
 const rows=[];
 for(const t of info.times){const img=new Image();img.src='/cached?k='+key+'&t='+t;await img.decode();
  g.drawImage(img,0,0,c.width,c.height);const d=g.getImageData(0,0,c.width,c.height).data,a=new Float32Array(c.width*c.height);
  for(let i=0;i<a.length;i++)a[i]=0.299*d[4*i]+0.587*d[4*i+1]+0.114*d[4*i+2];
  const b=await gray(t);rows.push({t,mad_full:mad(a,b,[0,0,1,1])});log.textContent='check '+key+' '+rows.length;}
 const res=await fetch('/result?k=check_cached_'+key,{method:'POST',body:JSON.stringify({key,seek_fallbacks:fallbacks,rows})});
 return {key,n:rows.length,fallbacks,status:res.status};};
</script>`;

http.createServer((req, res) => {
  const u = new URL(req.url, 'http://x');
  if (u.pathname === '/') { res.setHeader('content-type', 'text/html; charset=utf-8'); return res.end(page); }
  if (u.pathname === '/video') {
    const file = videos[u.searchParams.get('k')]?.file; if (!file) { res.statusCode = 404; return res.end(); }
    const size = fs.statSync(file).size, m = /bytes=(\d+)-(\d*)/.exec(req.headers.range || '');
    if (!m) { res.writeHead(200, { 'content-type': 'video/mp4', 'content-length': size, 'accept-ranges': 'bytes' }); return fs.createReadStream(file).pipe(res); }
    const a = +m[1], b = m[2] ? +m[2] : Math.min(a + 8e6, size - 1);
    res.writeHead(206, { 'content-type': 'video/mp4', 'content-range': `bytes ${a}-${b}/${size}`, 'content-length': b - a + 1, 'accept-ranges': 'bytes' });
    return fs.createReadStream(file, { start: a, end: b }).pipe(res);
  }
  if (u.pathname === '/cached') {
    const dir = videos[u.searchParams.get('k')]?.frames, t = Number(u.searchParams.get('t'));
    const f = dir && path.join(dir, `${t.toFixed(1)}.jpg`);
    if (!f || !fs.existsSync(f)) { res.statusCode = 404; return res.end(); }
    res.setHeader('content-type', 'image/jpeg'); return fs.createReadStream(f).pipe(res);
  }
  if (u.pathname === '/result' && req.method === 'POST') {
    const k = u.searchParams.get('k'); const chunks = [];
    req.on('data', c => chunks.push(c));
    req.on('end', () => { const o = JSON.parse(Buffer.concat(chunks).toString('utf8')); fs.writeFileSync(path.join(RUN, `motion_${k}.json`), JSON.stringify(o, null, 2) + '\n'); res.end('ok'); });
    return;
  }
  res.statusCode = 404; res.end();
}).listen(5532, () => console.log('motion server on 5532'));
