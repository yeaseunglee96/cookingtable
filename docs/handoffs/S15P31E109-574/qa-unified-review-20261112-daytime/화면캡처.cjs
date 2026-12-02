const {chromium}=require('playwright'); const path=require('node:path');
(async()=>{
 const b=await chromium.launch({headless:true,executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe'});
 const out='C:/Users/SSAFY/.codex/worktrees/review-ir-qa-573/S15P31E109/docs/handoffs/S15P31E109-574/qa-unified-review-20261112-daytime';
 for(const mode of ['360기본','360글씨확대모사','360짧은높이']) {
  const p=await b.newPage({viewport:{width:360,height:mode==='360짧은높이'?500:780}});
  await p.route('**/*',r=>r.request().url().startsWith('http://127.0.0.1:18744/')?r.continue():r.abort());
  await p.addInitScript(()=>{let steps=[{label:'재료를 깨끗하게 씻고 한입 크기로 썰어 준비하기',start:0,end:10},{label:'팬에 넣고 골고루 볶기',start:10,end:20},{label:'완성한 요리를 접시에 담기',start:20,end:30}];localStorage.setItem('cooking-app-draft-v1',JSON.stringify({rec:{id:'synthetic',dish:'합성 검수',date:'2026-11-12',duration:30,steps,firstSteps:steps,origin:'read',readId:'fixture-read',train:false,mark:false,mime:'video/mp4'},uri:'http://127.0.0.1:18744/fake.mp4',at:new Date().toISOString()}));});
  await p.goto('http://127.0.0.1:18744/app/');await p.getByText('단계가 맞게 나뉘었나요?').waitFor();await p.waitForTimeout(3500);
  if(mode==='360글씨확대모사') await p.addStyleTag({content:'html { zoom: 1.3; }'});
  if(mode==='360짧은높이'){await p.getByRole('button',{name:/1단계 재료를/}).click();await p.getByLabel('1단계 이름').focus();}
  await p.screenshot({path:path.join(out,`${mode}.png`)});
  console.log(mode,JSON.stringify(await p.evaluate(()=>({view:innerWidth,scroll:document.documentElement.scrollWidth, height:innerHeight}))));await p.close();
 }
 await b.close();
})().catch(e=>{console.error(e);process.exit(1)});
