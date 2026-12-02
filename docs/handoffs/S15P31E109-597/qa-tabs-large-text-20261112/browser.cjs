const { chromium } = require(process.env.TEMP + '/codex-fontqa/node_modules/playwright');
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
(async()=>{const browser=await chromium.launch({headless:true,executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe'});const results=[];
 for(const cfg of [{name:'mobile',width:360,height:780,zoom:1},{name:'mobile130',width:360,height:780,zoom:1.3},{name:'foldrail',width:1024,height:700,zoom:1}]){
  const p=await browser.newPage({viewport:{width:cfg.width,height:cfg.height}});
  await p.route('**/*',r=>r.request().url().startsWith('http://localhost:19084/')?r.continue():r.abort());
  await p.addInitScript(()=>localStorage.setItem('recipick-onboarded','1'));
  await p.goto('http://localhost:19084/settings',{waitUntil:'domcontentloaded',timeout:120000});
  await p.getByRole('tab',{name:'홈',exact:true}).waitFor({timeout:60000});if(cfg.zoom!==1)await p.addStyleTag({content:`html{zoom:${cfg.zoom}}`});await p.waitForTimeout(1200);
  let details=await p.evaluate(()=>({width:innerWidth,scroll:document.documentElement.scrollWidth,tabs:[...document.querySelectorAll('[role=tab]')].map(t=>{const label=t.lastElementChild, range=document.createRange();range.selectNodeContents(label);const tbox=t.getBoundingClientRect(),box=label.getBoundingClientRect(),rects=[...range.getClientRects()].map(r=>({left:r.left,right:r.right,top:r.top,bottom:r.bottom}));return {name:t.getAttribute('aria-label'),text:label.textContent,tab:{left:tbox.left,right:tbox.right,top:tbox.top,bottom:tbox.bottom},label:{left:box.left,right:box.right,top:box.top,bottom:box.bottom,scrollWidth:label.scrollWidth,clientWidth:label.clientWidth,scrollHeight:label.scrollHeight,clientHeight:label.clientHeight,fontSize:getComputedStyle(label).fontSize},rects}}),shoot:(()=>{const e=document.querySelector('[aria-label="요리 찍기"]'),r=e.getBoundingClientRect();return {left:r.left,right:r.right,top:r.top,bottom:r.bottom,width:r.width,height:r.height}})()}));
  assert.equal(details.tabs.length,3);assert.ok(details.scroll<=details.width+1);assert.ok(details.shoot.width>=44 && details.shoot.height>=44);assert.ok(details.shoot.left>=0&&details.shoot.right<=cfg.width);
  for(const t of details.tabs){assert.equal(t.label.fontSize,'15px');assert.ok(t.label.scrollWidth<=t.label.clientWidth+1,t.name+' 가로 잘림');assert.ok(t.label.scrollHeight<=t.label.clientHeight+1,t.name+' 세로 잘림');assert.ok(t.rects.every(r=>r.left>=t.tab.left-1&&r.right<=t.tab.right+1&&r.top>=t.tab.top-1&&r.bottom<=t.tab.bottom+1),t.name+' 영역 밖');}
  await p.screenshot({path:path.join(__dirname,cfg.name+'.png')});
  for(const [name,route] of [['홈','/'],['기록장','/me'],['둘러보기','/explore']]){await p.getByRole('tab',{name,exact:true}).click();await p.waitForURL(u=>u.pathname===route);}
  await p.getByRole('button',{name:'요리 찍기'}).click();await p.waitForURL(u=>u.pathname==='/capture');
  results.push({scenario:cfg,...details,clicks:['/','/me','/explore','/capture']});await p.close();
 }fs.writeFileSync(path.join(__dirname,'result.json'),JSON.stringify(results,null,2));await browser.close();console.log('탭 3개와 촬영 접근, 360 기본·확대·가로 rail 통과');})().catch(e=>{console.error(e);process.exit(1)});
