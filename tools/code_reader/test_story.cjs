// Story markup unit checks, then a real-browser hover/pin/escape check against two local servers.
// Usage: node tools/code_reader/test_story.cjs [--screenshot out.png] [--unit-only]
// Browser part needs Playwright (PLAYWRIGHT=<module path> or a resolvable "playwright") and Edge or Chromium.
const assert=require('node:assert/strict');
const fs=require('node:fs'),os=require('node:os'),path=require('node:path'),crypto=require('node:crypto');
const {spawn,execFileSync}=require('node:child_process');
const M=require('./web/markup.js');
const args=process.argv.slice(2),shot=args.includes('--screenshot')?args[args.indexOf('--screenshot')+1]:null;

const tokens=M.inline('앞 [[용어 하나|create:99]] 와 `code` **굵게** [[범위|put-part:133-136]] 끝');
assert.deepEqual(tokens.map(t=>t.kind),['text','term','text','code','text','strong','text','term','text']);
assert.equal(tokens.map(t=>t.text).join(''),'앞 용어 하나 와 code 굵게 범위 끝');
assert.deepEqual(M.parseRef('put-part:133-136',{'put-part':{start_line:117,end_line:161}}),{source:'put-part',start:133,end:136});
assert.deepEqual(M.parseRef('put-part',{'put-part':{start_line:117,end_line:161}}),{source:'put-part',start:117,end:161});
assert.deepEqual(M.parseRef('put-part:140',{'put-part':{start_line:117,end_line:161}}),{source:'put-part',start:140,end:140});
assert.equal(M.parseRef('missing:1',{'put-part':{start_line:1,end_line:2}}),null);
assert.equal(M.inline('<img src=x onerror=alert(1)>')[0].text,'<img src=x onerror=alert(1)>');
const generated=M.storyFrom({steps:[{id:'a',title:'1. 시작',explanation:'설명',source_ids:['s'],question:'q',answer:'a',input:'입력'}]});
assert.equal(generated.generated,true);assert.deepEqual(generated.chapters[0].blocks.map(b=>b.type),['p','facts','code','qa']);
const checked=M.inline('앞 [[잠금|create:99|!quota-lock]] 뒤');
assert.deepEqual(checked[1],{kind:'term',text:'잠금',ref:'create:99',check:'quota-lock'});
const order=M.checksFrom({checks:[{id:'b',kinds:['limit'],reason:'둘'},{id:'a',kinds:['security'],reason:'하나'}],chapters:[
 {id:'one',title:'t',blocks:[{type:'p',text:'[[x|s|!a]]'}]},{id:'two',title:'t',blocks:[{type:'code',ref:'s',check:'b'}]}]});
assert.deepEqual(order.map(c=>[c.id,c.chapter]),[['a','one'],['b','two']],'checks follow reading order, not declaration order');
assert.equal(M.kindLabel('data-write'),'데이터 쓰기');
console.log('markup: inline tokens, refs, check markers, raw-text safety and step fallback PASS');
if(args.includes('--unit-only'))process.exit(0);

function loadPlaywright(){
 for(const name of [process.env.PLAYWRIGHT,'playwright',path.join(os.homedir(),'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright')].filter(Boolean)){try{return require(name);}catch{}}
 console.error('Playwright not found: set PLAYWRIGHT=<path to playwright module>. Browser hover check NOT run.');process.exit(2);
}
const here=__dirname,python=process.env.PYTHON||'python';
function serve(extra){
 const port=20000+crypto.randomInt(20000);
 const child=spawn(python,[path.join(here,'server.py'),'--port',String(port),...extra],{stdio:['ignore','pipe','inherit']});
 return {child,base:'http://127.0.0.1:'+port,ready:(async()=>{for(let i=0;i<80;i++){try{const r=await fetch('http://127.0.0.1:'+port+'/api/code-reading/v1/health');if(r.ok)return;}catch{}await new Promise(r=>setTimeout(r,150));}throw Error('server did not start');})()};
}
function hostileFixture(){
 // A source whose text looks like markup must stay text inside the hover card.
 const dir=fs.mkdtempSync(path.join(os.tmpdir(),'reader-story-')),lessons=path.join(dir,'walkthroughs');fs.mkdirSync(lessons);
 const raw='const a = "<img src=x onerror=window.__pwned=1>";\n// </pre><script>window.__pwned=2</script>\n';
 fs.writeFileSync(path.join(dir,'hostile.js'),raw);
 const sha=crypto.createHash('sha256').update(raw).digest('hex'),src={main:{path:'hostile.js',sha256:sha,start_line:1,end_line:2}};
 const lesson={schema_version:'1.1',id:'hostile',title:'적대적 소스 표시',issues:[{key:'LOCAL-1'}],snapshot:{head:'0000000',dirty:false,digest:sha,mode:'worktree-file-hashes'},sources:src,
  steps:[{id:'one',title:'한 단계',explanation:'설명',source_ids:['main'],question:'질문',answer:'답',next:[]}],edges:[],
  story:{chapters:[{id:'only',title:'제목',blocks:[{type:'p',text:'여기 [[위험한 줄|main:1-2]] 이 있습니다.'}]}]},
  action:{type:'code_reading.open',method:'GET',href:'/read/hostile',walkthrough_id:'hostile',snapshot_digest:sha}};
 fs.writeFileSync(path.join(lessons,'hostile.json'),JSON.stringify(lesson));
 return {dir,lessons};
}
(async()=>{
 const {chromium}=loadPlaywright(),fixture=hostileFixture();
 const main=serve([]),other=serve(['--root',fixture.dir,'--lessons',fixture.lessons,'--brand','MY TOOL','--no-git-snapshots']);
 let browser;
 try{
  await Promise.all([main.ready,other.ready]);
  browser=await chromium.launch({channel:process.env.BROWSER_CHANNEL||'msedge'}).catch(()=>chromium.launch());
  const page=await browser.newPage({viewport:{width:1440,height:900}}),errors=[];
  page.on('console',m=>{if(m.type()==='error')errors.push(m.text());});page.on('pageerror',e=>errors.push(e.message));
  await page.goto(main.base+'/read/upload-resumable-story');await page.waitForSelector('.term');
  assert.equal(await page.locator('.chapter').count(),8);
  assert.ok(await page.evaluate(async()=>{await document.fonts.ready;return document.fonts.check('16px "LINE Seed KR"')&&getComputedStyle(document.querySelector('.chapter p')).fontFamily.includes('LINE Seed KR');}),'LINE Seed KR is loaded and applied');
  // Mini table of contents: bars only until hover/focus; current bar white, others grey; click jumps; Esc closes.
  const barColours=()=>page.$$eval('.toc a',as=>as.map(a=>[a.getAttribute('aria-current'),getComputedStyle(a.querySelector('.toc-bar')).backgroundColor]));
  const textShown=()=>page.$$eval('.toc-text',ts=>ts.filter(t=>t.getBoundingClientRect().width>20).length);
  await page.mouse.move(900,450);
  assert.equal(await textShown(),0,'collapsed: no chapter titles visible');
  assert.ok((await page.$eval('.toc',t=>t.getBoundingClientRect().width))<=72,'collapsed strip is narrow');
  let colours=await barColours();assert.equal(colours.length,8);
  assert.deepEqual(colours.map(c=>c[1]),colours.map(c=>c[0]==='true'?'rgb(255, 255, 255)':'rgb(75, 85, 99)'));
  assert.equal(colours.filter(c=>c[0]==='true').length,1);assert.equal(colours[0][0],'true','first chapter is current at the top');
  assert.ok((await page.$eval('.toc',t=>t.getBoundingClientRect().left))<=16,'strip sits at the left edge');
  const articleWidth=await page.$eval('#article',a=>a.getBoundingClientRect().width);assert.ok(articleWidth>=800&&articleWidth<=820,'reading column '+articleWidth);
  // ⚠ counts sit beside the bars while collapsed (letters + sign, not colour alone) and stay in the open panel.
  const expected=[0,0,2,3,0,2,1,0];
  const counts=()=>page.$$eval('.toc-count',cs=>cs.map(c=>{const r=c.getBoundingClientRect();return {text:c.textContent,shown:r.width>0&&r.right<=80}}));
  assert.deepEqual((await counts()).map(c=>c.text),expected.map(n=>n?'⚠'+n+' (확인 지점 '+n+'개)':''));
  assert.ok((await counts()).filter((c,i)=>expected[i]).every(c=>c.shown),'counts visible in the collapsed strip');
  if(shot)await page.screenshot({path:shot.replace(/\.png$/,'-toc.png')});
  await page.hover('.toc');await page.waitForTimeout(250);
  assert.equal(await textShown(),8,'hover opens the panel with all titles');
  assert.equal((await counts()).filter(c=>c.text.startsWith('⚠')).length,expected.filter(Boolean).length,'counts stay in the open panel');
  if(shot)await page.screenshot({path:shot.replace(/\.png$/,'-toc-open.png')});
  await page.locator('.toc a[href="#ch-effect"]').click();await page.waitForTimeout(400);
  assert.equal(await page.evaluate(()=>location.hash),'#ch-effect');
  assert.ok(Math.abs(await page.$eval('#ch-effect',s=>s.getBoundingClientRect().top))<120,'click scrolls to the chapter');
  colours=await barColours();assert.equal(colours.find(c=>c[0]==='true')&&colours.findIndex(c=>c[0]==='true'),7,'current bar follows the scroll');
  assert.equal(colours[7][1],'rgb(255, 255, 255)');
  await page.mouse.move(900,450);await page.waitForTimeout(250);assert.equal(await textShown(),0,'panel closes after the click and pointer leave');
  await page.evaluate(()=>scrollTo(0,0));await page.waitForTimeout(200);
  await page.locator('.toc a').first().focus();await page.waitForTimeout(250);
  assert.equal(await textShown(),8,'keyboard focus opens the panel');
  await page.keyboard.press('Escape');await page.waitForTimeout(250);
  assert.equal(await textShown(),0,'Esc closes the panel');
  // Check points: list at the top, ⚠ on the term, kinds and reason at the top of the card, list click jumps there.
  assert.equal(await page.isVisible('#checks'),true);assert.equal(await page.textContent('#checks-title'),'이 자료의 확인 지점 8개');
  assert.equal(await page.locator('#check-list a').count(),8);assert.equal(await page.locator('.term.check').count(),8);
  assert.equal(await page.$$eval('.term.check',ts=>ts.every(t=>t.querySelector('.warn-sign').textContent==='⚠'&&t.querySelector('.sr-only').textContent==='확인 지점: ')),true);
  assert.deepEqual(await page.$$eval('#check-list .check-kinds',ks=>ks.slice(0,3).map(k=>k.textContent)),['⚠한도','⚠한도','⚠한도']);
  await page.locator('#check-list a[href="#chk-part-owner-lock"]').click();await page.waitForSelector('#card:not([hidden]) .code-line');
  assert.equal(await page.evaluate(()=>[location.hash,document.activeElement.id].join(' ')),'#chk-part-owner-lock chk-part-owner-lock','list click moves focus to the marked term');
  const box=await page.$eval('#chk-part-owner-lock',t=>{const r=t.getBoundingClientRect();return r.top>0&&r.bottom<innerHeight;});assert.ok(box,'the marked term is on screen');
  assert.equal(await page.$eval('#card',c=>c.firstElementChild.id),'card-check','check note is the first thing in the card');
  assert.equal(await page.textContent('#card-check-kinds'),'확인 지점 · 보안 · 데이터 쓰기');
  assert.match(await page.textContent('#card-check-reason'),/^owned\(actor, id, true\)가 소유자 확인과 행 잠금을/);
  assert.deepEqual(await page.$$eval('#card-code .code-line',rows=>rows.map(r=>r.dataset.line)),['142','143','144','145','146','147']);
  if(shot)await page.screenshot({path:shot.replace(/\.png$/,'-check.png')});
  await page.keyboard.press('Escape');await page.waitForSelector('#card',{state:'hidden'});
  await page.locator('.term[data-ref="put-part:128"]').hover();await page.waitForSelector('#card:not([hidden]) .code-line');
  assert.equal(await page.isVisible('#card-check'),false,'ordinary terms show no check note');
  await page.mouse.move(1430,890);await page.waitForSelector('#card',{state:'hidden'});await page.evaluate(()=>scrollTo(0,0));await page.waitForTimeout(200);
  // Regression for "a strange line appears on hover": inspect frames while transitions run 10x slower.
  const cdp=await page.context().newCDPSession(page);await cdp.send('Animation.enable');await cdp.send('Animation.setPlaybackRate',{playbackRate:0.1});
  await page.mouse.move(900,450);await page.waitForTimeout(300);
  const tocFrame=()=>page.evaluate(()=>{const t=document.querySelector('.toc'),texts=[...document.querySelectorAll('.toc-text')].map(x=>x.getBoundingClientRect());
   return {w:Math.round(t.getBoundingClientRect().width),tallestTitle:Math.round(Math.max(...texts.map(x=>x.height))),narrowestShown:Math.round(Math.min(...texts.filter(x=>x.height>2).map(x=>x.width).concat([999])))};});
  const frames=[];await page.mouse.move(28,450);for(let i=0;i<6;i++)frames.push(await tocFrame());
  await page.mouse.move(900,450);for(let i=0;i<4;i++)frames.push(await tocFrame());
  assert.ok(frames.slice(0,6).some(f=>f.w===300),'hover after a keyboard Esc opens the panel again: '+JSON.stringify(frames.slice(0,6)));
  for(const f of frames){assert.ok(f.w<=72||f.w===300,'panel width snaps, never in between: '+JSON.stringify(f));assert.ok(f.tallestTitle<=50&&f.narrowestShown>=60,'titles never wrap into a letter column: '+JSON.stringify(f));}
  await cdp.send('Animation.setPlaybackRate',{playbackRate:1});
  // The hover card must not draw an empty bordered code strip while the source is loading.
  await page.route('**/sources/old-read',async r=>{await new Promise(x=>setTimeout(x,400));await r.continue();});
  const slow=page.locator('.term[data-ref="old-read:155"]');await slow.scrollIntoViewIfNeeded();await slow.hover();await page.waitForSelector('#card:not([hidden])');
  assert.equal(await page.$eval('#card-code',c=>c.childElementCount===0&&getComputedStyle(c).display),'none','empty code area is not drawn while loading');
  await page.waitForSelector('#card .code-line');assert.equal(await page.$eval('#card-code',c=>getComputedStyle(c).display),'block');
  await page.mouse.move(900,450);await page.waitForSelector('#card',{state:'hidden'});await page.unroute('**/sources/old-read');
  // Reduced motion: no transitions at all.
  await page.emulateMedia({reducedMotion:'reduce'});
  assert.deepEqual(await page.evaluate(()=>[document.querySelector('.toc'),document.querySelector('.toc-text')].map(n=>getComputedStyle(n).transitionDuration)),['0s','0s']);
  await page.emulateMedia({reducedMotion:'no-preference'});await page.evaluate(()=>scrollTo(0,0));
  const term=page.locator('.term[data-ref="put-part:151"]');await term.scrollIntoViewIfNeeded();
  await term.hover();await page.waitForSelector('#card:not([hidden]) .code-line');
  assert.equal(await page.textContent('#card-name'),'UploadSessions.java');
  const meta=await page.textContent('#card-meta');assert.match(meta,/151–151행/);assert.match(meta,/SHA-256 95cc8eae0b4b/);assert.match(meta,/커밋 81f2c9dbd0/);
  assert.deepEqual(await page.$$eval('#card-code .code-line',rows=>rows.map(r=>r.dataset.line)),['151']);
  assert.match(await page.textContent('#card-code'),/ATOMIC_MOVE/);
  assert.match(await page.$eval('#card-code .line-content span',n=>getComputedStyle(n).fontFamily),/^"JetBrains Mono"/,'hover card code is monospace');
  await page.mouse.move(5,890);await page.waitForSelector('#card',{state:'hidden'});
  await term.click();await page.mouse.move(5,890);await page.waitForTimeout(400);
  assert.equal(await page.isVisible('#card'),true,'clicked card stays pinned');assert.equal(await page.getAttribute('#card','class'),'code-card pinned');
  await page.keyboard.press('Escape');await page.waitForSelector('#card',{state:'hidden'});
  assert.equal(await page.evaluate(()=>document.activeElement.dataset.ref),'put-part:151','focus returns to the term');
  const range=page.locator('.term[data-ref="put-part:133-136"]');await range.focus();await page.waitForSelector('#card:not([hidden]) .code-line');
  assert.deepEqual(await page.$$eval('#card-code .code-line',rows=>rows.map(r=>r.dataset.line)),['133','134','135','136']);
  await page.keyboard.press('Escape');
  const block=page.locator('#ch-part .code-toggle').first();assert.equal(await page.locator('#ch-part .code-body').first().isHidden(),true,'code is folded by default');
  await block.click();await page.waitForSelector('#ch-part .block-code .code-line');
  assert.equal(await page.locator('#ch-part .block-code .code-line').count(),161-117+1);
  // Code is monospace with Hangul falling back to LINE Seed KR; prose stays LINE Seed KR.
  const mono=await page.evaluate(async()=>{
   await document.fonts.ready;const pre=document.querySelector('#ch-part .block-code'),style=getComputedStyle(pre.querySelector('.line-content span'));
   const rows=[...pre.querySelectorAll('.code-line')],lefts=new Set(rows.map(r=>Math.round(r.querySelector('.line-content').getBoundingClientRect().left*10)/10));
   const ctx=document.createElement('canvas').getContext('2d');ctx.font=style.fontSize+' "JetBrains Mono"';const cw=ctx.measureText('M').width;
   // Leading spaces x one character width must equal where the first visible character is drawn.
   const bad=[];for(const r of rows){const c=r.querySelector('.line-content'),text=c.textContent,indent=text.length-text.trimStart().length;if(!indent||indent===text.length)continue;
    const walker=document.createTreeWalker(c,NodeFilter.SHOW_TEXT);let seen=0,node;while((node=walker.nextNode())&&seen+node.length<=indent)seen+=node.length;
    const range=document.createRange();range.setStart(node,indent-seen);range.setEnd(node,indent-seen+1);
    const dx=range.getBoundingClientRect().left-c.getBoundingClientRect().left;if(Math.abs(dx-indent*cw)>0.6)bad.push([r.dataset.line,indent,dx,indent*cw]);}
   return {check:document.fonts.check(style.fontSize+' "JetBrains Mono"'),family:style.fontFamily,prose:getComputedStyle(document.querySelector('.chapter p')).fontFamily,
    iM:ctx.measureText('iiii').width===ctx.measureText('MMMM').width,lefts:lefts.size,bad};
  });
  assert.ok(mono.check&&mono.family.startsWith('"JetBrains Mono"')&&mono.family.includes('LINE Seed KR'),'code uses JetBrains Mono with LINE Seed KR fallback: '+mono.family);
  assert.ok(mono.prose.startsWith('"LINE Seed KR"'),'prose stays LINE Seed KR');
  assert.ok(mono.iM,'code font is fixed width');assert.equal(mono.lefts,1,'every row starts its code at the same x');assert.deepEqual(mono.bad,[],'indentation lands on the character grid');
  if(shot){await page.locator('#ch-part').scrollIntoViewIfNeeded();await block.click();const t=page.locator('#ch-part .term[data-ref="put-part:142-147"]');await t.click();await page.waitForSelector('#card:not([hidden]) .code-line');await page.waitForTimeout(150);await page.screenshot({path:shot});}
  await page.goto(main.base+'/read/S15P31E109-210');await page.waitForSelector('.chapter');
  assert.equal(await page.locator('.chapter').count(),(await (await fetch(main.base+'/api/code-reading/v1/walkthroughs/S15P31E109-210')).json()).steps.length,'old lessons open as one chapter per step');
  assert.equal(await page.isVisible('#checks'),false,'no check list when a lesson declares none');assert.equal(await page.locator('.toc-count .warn-sign').count(),0);
  await page.goto(other.base+'/read/hostile');await page.waitForSelector('.term');
  assert.equal(await page.textContent('#brand'),'MY TOOL');assert.equal(await page.textContent('#eyebrow'),'LOCAL-1');
  await page.locator('.term').hover();await page.waitForSelector('#card:not([hidden]) .code-line');
  assert.equal(await page.locator('#card img, #card script').count(),0);assert.match(await page.textContent('#card-code'),/<img src=x onerror=/);
  assert.equal(await page.evaluate(()=>window.__pwned),undefined);
  assert.deepEqual(errors,[]);
  // Narrow screen: strip stays at the edge and does not cover the text column.
  await page.setViewportSize({width:390,height:844});await page.goto(main.base+'/read/upload-resumable-story');await page.waitForSelector('.term');await page.mouse.move(380,800);
  const narrow=await page.evaluate(()=>({toc:document.querySelector('.toc').getBoundingClientRect().right,text:document.querySelector('.chapter p').getBoundingClientRect().left,scroll:document.documentElement.scrollWidth}));
  assert.ok(narrow.toc<=narrow.text,'narrow: bars left of the text '+JSON.stringify(narrow));assert.ok(narrow.scroll<=390,'narrow: no horizontal page scroll');
  console.log('browser: hover preview, pin, Escape+focus, sub-range lines, folded code, step fallback, CLI root/brand, hostile text, monospace code grid, mini TOC, check points (list jump, card note, TOC counts), no stray hover lines PASS'+(shot?' · screenshot '+shot:''));
 }finally{
  if(browser)await browser.close();main.child.kill();other.child.kill();fs.rmSync(fixture.dir,{recursive:true,force:true});
 }
})().catch(e=>{console.error(e);process.exit(1);});
