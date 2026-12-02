const fs=require('node:fs');
const path=require('node:path');
const {chromium}=require('C:/Users/SSAFY/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright');
const root=__dirname;
const url=process.env.DASHBOARD_URL||'http://127.0.0.1:8778/';
(async()=>{
  const browser=await chromium.launch({executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless:true});
  const results=[];
  let original;
  const statePath=path.join(root,'live_status.json');
  try{
    for(const [name,width,height] of [['desktop',1440,1000],['mobile',390,844]]){
      const page=await browser.newPage({viewport:{width,height}});
      const errors=[];page.on('pageerror',e=>errors.push(e.message));
      await page.goto(url);await page.locator('.role-card').first().waitFor();await page.evaluate(()=>document.fonts.ready);
      await page.screenshot({path:path.join(root,'preview_'+name+'.png'),fullPage:false});
      const before=await page.locator('#node-detail').innerText();
      await page.locator('[data-node="job"]').click();
      if(await page.locator('#node-detail').innerText()===before)throw Error('Node selection did not update detail');
      await page.locator('[data-case]').first().click();await page.locator('dialog[open]').waitFor();
      if(await page.locator('.contract-detail').count()!==1)throw Error('Friendly contract explanation missing');
      if(!await page.locator('.contract-detail').innerText().then(t=>t.includes('언제 필요한가요?')&&t.includes('어떻게 동작하나요?')&&t.includes('실제 사용 예시')))throw Error('Contract explanation sections missing');
      await page.locator('.contract-detail details summary').click();
      if(!await page.locator('.contract-detail details[open] pre').isVisible())throw Error('Original contract disclosure unavailable');
      await page.locator('#close-dialog').click();
      await page.locator('[data-filter="proposed"]').click();
      await page.locator('[data-filter="all"]').click();
      await page.locator('[data-run]').first().click();await page.locator('dialog[open] pre').waitFor();
      await page.locator('#close-dialog').click();
      const details=await page.evaluate(()=>({font:getComputedStyle(document.body).fontFamily,overflow:document.documentElement.scrollWidth>innerWidth,roles:document.querySelectorAll('.role-card').length,runs:document.querySelectorAll('[data-run]').length,nodes:document.querySelectorAll('[data-node]').length}));
      const mapped=await page.evaluate(()=>current.contracts.filter(c=>!current.contract_explanations.cases[c.case_id]).map(c=>c.case_id));
      if(mapped.length)throw Error('Missing explanation for '+mapped.join(','));
      if(await page.locator('#release-plan .release-step').count()!==5)throw Error('Launch workflow missing');
      if(await page.locator('#pipeline-plan .release-step').count()!==5)throw Error('Swappable pipeline stages missing');
      const impact=page.locator('#pipeline-impact');
      await page.locator('#pipeline-change').selectOption('s3');
      if(!(await impact.innerText()).includes('S2 이분 탐색'))throw Error('Adaptive S2 reader dependency missing');
      await page.waitForTimeout(3500);
      if(await page.locator('#pipeline-change').inputValue()!=='s3')throw Error('Preview choice lost on refresh');
      await page.locator('#pipeline-change').selectOption('s2');
      if(!(await impact.innerText()).includes('개별 프레임 캐시'))throw Error('S2 replacement effect missing');
      await page.locator('#pipeline-plan').screenshot({path:path.join(root,'preview_pipeline_'+name+'.png')});
      if(await page.locator('[data-policy-tab]').count()!==7)throw Error('Operating policy tabs missing');
      await page.locator('[data-policy-tab="approval"]').click();
      if(!(await page.locator('#policy-content').innerText()).includes('병합·배포 승인은 포함되지'))throw Error('Approval authority boundary missing');
      await page.waitForTimeout(3500);
      if(await page.locator('[data-policy-tab="approval"]').getAttribute('aria-selected')!=='true')throw Error('Policy tab lost on refresh');
      for(const tab of ['branches','versions','jira','readability','automation','pr-types']){
        await page.locator('[data-policy-tab="'+tab+'"]').click();
        if(await page.locator('#policy-content tbody tr').count()<4)throw Error('Operating rules missing: '+tab);
      }
      await page.locator('[data-policy-tab="branches"]').click();
      await page.locator('#operating-policy').screenshot({path:path.join(root,'preview_policy_'+name+'.png')});
      results.push({name,errors,...details});
      if(errors.length||details.overflow||details.roles!==3||details.nodes!==8)throw Error('Browser validation failed '+JSON.stringify(results));
      if(name==='desktop'){
        original=fs.readFileSync(statePath);
        const status=JSON.parse(original.toString().replace(/^\uFEFF/,''));status.current_action='자동 갱신 검증 marker';status.updated_at=new Date().toISOString();
        fs.writeFileSync(statePath,JSON.stringify(status));
        await page.getByText('자동 갱신 검증 marker',{exact:true}).waitFor({timeout:12000});
        fs.writeFileSync(statePath,original);original=null;
        await page.waitForTimeout(3500);
        results.push({automatic_file_refresh_without_navigation:true});
        await page.screenshot({path:path.join(root,'preview_full.png'),fullPage:true});
      }
      await page.close();
    }
  }finally{
    if(original)fs.writeFileSync(statePath,original);
    await browser.close();
  }
  fs.writeFileSync(path.join(root,'validation.json'),JSON.stringify({verified_at:new Date().toISOString(),results},null,2));
  console.log(JSON.stringify(results));
})().catch(e=>{console.error(e);process.exit(1)});
