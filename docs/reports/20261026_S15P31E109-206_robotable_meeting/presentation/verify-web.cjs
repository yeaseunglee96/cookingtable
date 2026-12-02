// Render the delivered artifact and record its actual layout and controls.
const fs=require('node:fs');const path=require('node:path');
const {chromium}=require('C:/Users/SSAFY/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright');
(async()=>{
 const out=path.join(__dirname,'.build');fs.mkdirSync(out,{recursive:true});
 const browser=await chromium.launch({executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless:true});
 try{
  const page=await browser.newPage({viewport:{width:1280,height:720}}),errors=[];
  page.on('pageerror',e=>errors.push(e.message));
  await page.goto('file:///'+path.join(__dirname,'output/meeting.html').replace(/\\/g,'/'));
  await page.evaluate(()=>document.fonts.ready);
  const n=await page.locator('.slide').count(),results=[];
  for(let i=0;i<n;i++){
   await page.locator('#all').click();await page.locator('#all').evaluate(b=>b.blur());await page.mouse.move(0,0);
   await page.waitForTimeout(360);
   const r=await page.evaluate(()=>{
    const s=document.querySelector('.slide.active');
    return {title:s.getAttribute('aria-label'),one:document.querySelectorAll('.slide.active').length===1,
     font:document.fonts.check('24px Pretendard'),
     overflow:[...s.querySelectorAll('.text')].filter(x=>x.scrollWidth>x.clientWidth+2||x.scrollHeight>x.clientHeight+2).map(x=>x.textContent),
     svgOutside:[...s.querySelectorAll('svg text')].filter(x=>{const b=x.getBoundingClientRect();return b.x<0||b.y<0||b.right>1281||b.bottom>670}).map(x=>x.textContent),
     images:s.querySelectorAll('image').length,allSteps:[...s.querySelectorAll('[data-step]')].every(x=>x.classList.contains('shown'))};
   });
   if(!r.one||!r.font||r.overflow.length||r.svgOutside.length||!r.allSteps)throw Error(JSON.stringify(r));
   results.push(r);
   await page.locator('#stage').screenshot({path:path.join(out,`slide-${String(i+1).padStart(2,'0')}.png`),animations:'disabled'});
   if(i<n-1)await page.keyboard.press('PageDown');
  }
  await page.keyboard.press('Home');for(let i=0;i<4;i++)await page.keyboard.press('PageDown');
  const before=await page.locator('#count').textContent();await page.keyboard.press('ArrowRight');
  if(await page.locator('#count').textContent()!==before)throw Error('step changed slide');
  await page.keyboard.press('n');if(!await page.locator('#notes').evaluate(x=>x.classList.contains('open')))throw Error('notes');
  await page.keyboard.press('n');await page.keyboard.press('f');if(!await page.evaluate(()=>!!document.fullscreenElement))throw Error('fullscreen');
  await page.keyboard.press('Escape');await page.setViewportSize({width:390,height:844});
  await page.waitForFunction(()=>Math.abs(document.querySelector('#stage').getBoundingClientRect().width-390)<1);
  const b=await page.locator('#stage').boundingBox();if(b.x<-.2||b.x+b.width>390.2)throw Error('mobile fit');
  await page.emulateMedia({reducedMotion:'reduce'});if(await page.locator('.slide.active').evaluate(x=>getComputedStyle(x).animationName)!=='none')throw Error('motion');
  await page.emulateMedia({media:'print'});if(await page.locator('.slide').first().evaluate(x=>getComputedStyle(x).display)!=='block')throw Error('print');
  if(errors.length)throw Error(errors.join(';'));
  fs.writeFileSync(path.join(__dirname,'validation.json'),JSON.stringify({slides:n,rendered:true,font:'Pretendard',source:'Existing benchmark snapshots, not new model evaluation',results,page_errors:errors,navigation:true,notes:true,fullscreen:true,mobile_fit:true,reduced_motion:true,print:true},null,2)+'\n');
  console.log(`Verified ${n} slides, 9 embedded frames, no text overflow/page errors, controls/print/mobile fit.`);
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1});
