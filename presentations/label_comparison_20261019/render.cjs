const fs = require('fs');
const path = require('path');
const {pathToFileURL} = require('url');
const {chromium} = require('C:/Users/SSAFY/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright');

(async()=>{
  const out=__dirname;
  const browser=await chromium.launch({executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe',headless:true});
  const context=await browser.newContext({viewport:{width:1920,height:1080},deviceScaleFactor:1,offline:true});
  const page=await context.newPage();
  const errors=[];
  page.on('pageerror',e=>errors.push(e.message));
  await page.goto(pathToFileURL(path.join(out,'index.html')).href,{waitUntil:'load'});
  await page.evaluate(()=>document.fonts.ready);
  const font=await page.evaluate(()=>({loaded:document.fonts.check('30px Pretendard'),count:document.fonts.size,family:getComputedStyle(document.querySelector('h1')).fontFamily}));
  if(!font.loaded||!font.count||!font.family.startsWith('Pretendard'))throw Error('Pretendard not loaded');
  if(!await page.evaluate(()=>[...document.images].every(i=>i.complete&&i.naturalWidth>0)))throw Error('Missing frame images');
  await page.evaluate(()=>document.body.classList.add('capture'));
  const findings=[];
  for(const [id,file,w,h] of [['overview','01-comparison-overview.png',1920,1080],['company','02-company-labels.png',1600,1800],['ours','03-our-labels.png',1600,1800]]){
    await page.setViewportSize({width:w,height:h});
    await page.evaluate(id=>showSheet(id),id);
    const check=await page.locator('#'+id).evaluate(s=>{
      const bounds=s.getBoundingClientRect();
      const outside=[...s.querySelectorAll('h1,h2,h3,p,.raw-row,.stage-row,.takeaway,figcaption,footer,.intro-grid')].filter(e=>{const r=e.getBoundingClientRect();return r.left<bounds.left-1||r.right>bounds.right+1||r.top<bounds.top-1||r.bottom>bounds.bottom+1;}).map(e=>e.textContent);
      const overflow=[...s.querySelectorAll('.card p,.card dd,.raw-row span,.stage-row strong,figcaption b,.seg span')].filter(e=>e.scrollWidth>e.clientWidth+2||(e.matches('.seg span')&&e.getBoundingClientRect().width>e.parentElement.getBoundingClientRect().width-2)).map(e=>e.textContent);
      const footer=s.querySelector('footer').getBoundingClientRect();
      const content=s.querySelector('.takeaway,.overview-bottom').getBoundingClientRect();
      return {id:s.id,outside,overflow,footerOverlap:content.bottom>footer.top-12};
    });
    findings.push(check);
    await page.screenshot({path:path.join(out,file)});
  }
  await page.evaluate(()=>showSheet('overview'));
  await page.keyboard.press('ArrowRight');
  if(!await page.locator('#company').evaluate(e=>e.classList.contains('active')))throw Error('Navigation failed');
  if(errors.length)throw Error(errors.join('\n'));
  fs.writeFileSync(path.join(out,'validation.json'),JSON.stringify({offline:true,font,imagesLoaded:true,sheets:findings,pageErrors:errors},null,2));
  await browser.close();
  if(findings.some(x=>x.outside.length||x.overflow.length||x.footerOverlap))throw Error(JSON.stringify(findings));
  console.log('PASS: offline font and frames, three PNGs, layout bounds, keyboard navigation.');
})().catch(e=>{console.error(e);process.exit(1)});
