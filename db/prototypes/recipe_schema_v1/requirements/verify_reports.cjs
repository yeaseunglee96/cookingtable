const {chromium}=require('C:/Users/rlead/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright');
const fs=require('node:fs');
const path=require('node:path');
const {pathToFileURL,fileURLToPath}=require('node:url');
(async()=>{
  const browser=await chromium.launch({headless:true});
  const results=[];
  for(const file of ['company_recipe_requirements.html','postgresql_learning.html']){
    for(const [mode,width,height]of [['desktop',1280,900],['mobile',390,844]]){
      const page=await browser.newPage({viewport:{width,height}}),errors=[];
      page.on('pageerror',e=>errors.push(e.message));
      await page.goto(pathToFileURL(path.join(__dirname,file)).href);
      const state=await page.evaluate(()=>({
        title:document.title,bodyOverflow:document.documentElement.scrollWidth>innerWidth,
        sources:[...document.querySelectorAll('a')].filter(a=>a.href.startsWith('file:')).map(a=>a.href),
        anchors:[...document.querySelectorAll('a[href^="#"]')].every(a=>document.querySelector(a.getAttribute('href'))),
        canvases:[...document.querySelectorAll('canvas')].map(c=>{
          const p=c.getContext('2d').getImageData(0,0,c.width,c.height).data,colors=new Set();
          for(let i=0;i<p.length;i+=4)colors.add(`${p[i]},${p[i+1]},${p[i+2]},${p[i+3]}`);
          return{id:c.id,distinctColors:colors.size};
        })
      }));
      const missing=state.sources.filter(href=>!fs.existsSync(fileURLToPath(href)));
      if(errors.length||state.bodyOverflow||!state.anchors||missing.length||state.canvases.some(c=>c.distinctColors<5))throw new Error(JSON.stringify({file,mode,state,errors,missing}));
      if(file==='company_recipe_requirements.html'){
        for(const [id,text]of [['sparse','미수행 확정 불가'],['occluded','미수행 확정 불가'],['conditional','조건 불명'],['optional','정상 허용'],['confirmed','추가 정책 확인']]){
          await page.locator('#scenario').selectOption(id);
          if(!(await page.locator('#scenarioAnswer').innerText()).includes(text))throw new Error('Scenario mismatch: '+id);
        }
        await page.locator('#scenario').selectOption('sparse');
      }
      const base=file.replace('.html','');
      await page.screenshot({path:path.join(__dirname,`${base}_${mode}_first.png`)});
      await page.screenshot({path:path.join(__dirname,`${base}_${mode}_full.png`),fullPage:true});
      for(const section of ['namespace','constraints','apply','roles','inspect','recipe','absence']){
        const item=page.locator(`#${section}`);
        if(await item.count())await item.screenshot({path:path.join(__dirname,`${base}_${mode}_${section}.png`)});
      }
      results.push({file,mode,width,height,...state,errors,missing});
      await page.close();
    }
  }
  await browser.close();
  console.log(JSON.stringify({status:'passed',results},null,2));
})().catch(e=>{console.error(e);process.exitCode=1;});
