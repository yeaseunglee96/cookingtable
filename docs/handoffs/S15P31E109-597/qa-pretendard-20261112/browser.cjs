const { chromium } = require(process.env.TEMP + '/codex-fontqa/node_modules/playwright');
const path = require('node:path'); const fs = require('node:fs');
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe'});
 const results=[];
 for(const mode of ['normal','zoom130','font_failure']) {
  const p=await browser.newPage({viewport:{width:360,height:780}});
  await p.route('**/*',route=>{const u=route.request().url(); if(!u.startsWith('http://localhost:19083/'))return route.abort(); if(mode==='font_failure' && /Pretendard.*\.ttf/i.test(u))return route.abort();return route.continue();});
  await p.addInitScript(()=>localStorage.setItem('recipick-lab','1'));
  await p.goto('http://localhost:19083/settings',{waitUntil:'domcontentloaded',timeout:120000});
  await p.getByText('시험 기능',{exact:true}).first().waitFor({timeout:60000});
  await p.getByText('시험 기능',{exact:true}).first().click();
  await p.getByText('서버 주소 직접 넣기',{exact:true}).click();
  await p.getByLabel('학습 동의한 영상을 팀 서버로 보내기').click();
  const input=p.getByPlaceholder('서버 주소 (비우면 팀 서버 /api)'); await input.waitFor();
  const button=p.getByRole('button',{name:'연결 확인'}); await button.waitFor();
  if(mode==='zoom130') await p.addStyleTag({content:'html{zoom:1.3}'});
  await input.evaluate(el=>el.scrollIntoView({block:"center"})); await p.waitForTimeout(1500);
  let v=await p.evaluate(()=>{
   const inp=document.querySelector('input[placeholder="서버 주소 (비우면 팀 서버 /api)"]');
   const button=[...document.querySelectorAll('[role="button"]')].find(x=>x.getAttribute('aria-label')==='연결 확인');
   const label=button && [...button.querySelectorAll('*')].find(x=>x.textContent==='연결 확인');
   const face=name=>[...document.fonts].find(f=>f.family===name)?.status || 'absent';
   const rect=e=>{let r=e.getBoundingClientRect();return {width:r.width,height:r.height,left:r.left,right:r.right}};
   return {inputFont:getComputedStyle(inp).fontFamily,buttonFont:getComputedStyle(label).fontFamily,buttonWeight:getComputedStyle(label).fontWeight,input:rect(inp),button:rect(button),scrollWidth:document.documentElement.scrollWidth,viewport:innerWidth,fonts:{regular:face('Pretendard'),bold:face('PretendardBold'),icons:face('ionicons')}};
  });
  if(!v.inputFont.includes('Pretendard')||!v.buttonFont.includes('PretendardBold')||v.scrollWidth>v.viewport+1||v.fonts.icons!=='loaded')throw Error(mode+' 확인 실패 '+JSON.stringify(v));
  if(mode==='font_failure' && v.fonts.regular==='loaded')throw Error('차단 시험에서 Regular가 로드됨');
  if(mode!=='font_failure' && (v.fonts.regular!=='loaded'||v.fonts.bold!=='loaded'))throw Error('Pretendard 로딩 실패');
  await p.screenshot({path:path.join(__dirname,mode+'.png')}); results.push({mode,...v}); await p.close();
 }
 fs.writeFileSync(path.join(__dirname,'browser-result.json'),JSON.stringify(results,null,2));await browser.close();console.log(JSON.stringify(results,null,2));
})().catch(e=>{console.error(e);process.exit(1)});
