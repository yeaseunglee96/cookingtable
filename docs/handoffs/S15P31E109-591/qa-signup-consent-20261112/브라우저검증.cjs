const {chromium}=require('C:/Users/SSAFY/AppData/Local/Temp/review-ui-feaxullw/node_modules/playwright');
const assert=require('node:assert/strict');
const out='C:/Users/SSAFY/.codex/worktrees/review-ir-qa-573/S15P31E109/docs/handoffs/S15P31E109-591/qa-signup-consent-20261112';
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe'});
 for (const mode of ['success','lost','changed','account','large']) {
  const page=await browser.newPage({viewport:{width:360,height:780}}); let token='account-a', version='v1', requests=[], stored={}, lose=true;
  const policy=()=>({policy_version:version,purposes:['testimonial_use','video_use'].map(p=>({purpose:p,policy_text:p==='testimonial_use'?'제가 남긴 후기를 IR 자료와 발표에 인용하는 데 사용해도 좋아요. 자료와 발표는 온라인을 포함해 공개될 수 있습니다. 동의하지 않아도 이용할 수 있고 언제든 철회할 수 있습니다. 철회 후 새 활용을 중단하며 이미 공개된 자료의 회수는 별도 확인이 필요합니다. 모델 학습과 데이터 판매는 포함되지 않습니다.':'제가 따로 선택해 보낸 영상과 음성을 IR 자료와 발표에 사용하는 데 동의합니다. 자료와 발표는 온라인을 포함해 공개될 수 있습니다. 영상 전송과 공개는 별도 행동이며 동의만으로 이루어지지 않습니다. 동의하지 않아도 이용할 수 있고 언제든 철회할 수 있습니다. 철회 후 새 활용을 중단하며 이미 공개된 자료의 회수는 별도 확인이 필요합니다. 모델 학습과 데이터 판매는 포함되지 않습니다.',state:stored[p]||'unanswered',last_event:stored[p]?{policy_version:version}:null}))});
  await page.addInitScript(()=>{localStorage.setItem('recipick-web-login','1');localStorage.setItem('cooking-app-service',JSON.stringify({enabled:true,base:'http://127.0.0.1:18745/api/app/v1',registered:true}));});
  await page.route('**/*',async r=>{const u=r.request().url(); if(u.includes('/api/auth/token/refresh')) return r.fulfill({json:{access_token:token,expires_in:mode==='account'?0:3600}}); if(u.includes('/api/app/v1/me/usage-consents')) {if(r.request().method()==='GET') return r.fulfill({json:policy()}); const body=r.request().postDataJSON(); requests.push({body,auth:r.request().headers().authorization}); if(mode==='changed') {version='v2';return r.fulfill({status:409,json:{error:'policy'}})}; stored[body.purpose]=body.state; if(mode==='lost'&&lose){lose=false;return r.abort('failed')} return r.fulfill({json:{ok:true}}); } if(u.startsWith('http://127.0.0.1:18745/')) return r.continue(); return r.abort();});
  await page.goto('http://127.0.0.1:18745/app/usage-consent?next=%2Fsettings'); await page.getByText('후기 소개',{exact:true}).waitFor();
  if(mode==='large') {await page.addStyleTag({content:'html { zoom: 1.3; }'}); const dim=await page.evaluate(()=>({view:innerWidth,scroll:document.documentElement.scrollWidth}));assert.ok(dim.scroll<=dim.view);await page.screenshot({path:out+'/360큰글씨모사.png',fullPage:true}); console.log(mode,dim);await page.close();continue;}
  const radios=page.getByRole('radio'); await radios.nth(0).click(); await radios.nth(3).click(); if(mode==='account')token='account-b'; await page.getByRole('button',{name:'선택 저장하고 계속하기'}).click();
  if(mode==='lost'){await page.getByRole('button',{name:'저장 다시 확인하기'}).waitFor();await page.getByRole('button',{name:'저장 다시 확인하기'}).click();await page.waitForTimeout(500);assert.equal(requests[0].body.client_event_id,requests[1].body.client_event_id);assert.equal(requests[0].body.state,'granted');assert.equal(requests[2].body.state,'withdrawn');}
  if(mode==='changed'){await page.getByText('안내가 바뀌었어요. 다시 불러와 선택해 주세요.').waitFor();await page.getByRole('button',{name:'다시 확인하기'}).click();await page.getByText('후기 소개',{exact:true}).waitFor();assert.equal(requests.length,1);}
  if(mode==='account'){await page.getByText('로그인 계정이 바뀌었어요. 다시 확인해 주세요.').waitFor();assert.equal(requests.length,0);}
  if(mode==='success'){await page.waitForTimeout(600);assert.deepEqual(requests.map(x=>x.body.state),['granted','withdrawn']);}
  console.log(mode,'통과',requests.length); await page.close();
 }
 await browser.close();
})().catch(e=>{console.error(e);process.exit(1)});
