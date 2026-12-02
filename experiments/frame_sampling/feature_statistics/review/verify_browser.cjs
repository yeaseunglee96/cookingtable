const {chromium}=require('C:/Users/rlead/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright');
const fs=require('node:fs');
const path=require('node:path');
const {pathToFileURL,fileURLToPath}=require('node:url');
(async()=>{
  const browser=await chromium.launch({headless:true});
  const results=[];
  for(const [name,width,height] of [['desktop',1280,900],['mobile',390,844]]){
    const page=await browser.newPage({viewport:{width,height}}),errors=[];
    page.on('pageerror',e=>errors.push(e.message));
    await page.goto(pathToFileURL(path.join(__dirname,'report.html')).href);
    const state=await page.evaluate(()=>({overflow:document.documentElement.scrollWidth>innerWidth,
      links:[...document.querySelectorAll('a[href]')].map(a=>a.href).filter(a=>a.startsWith('file:'))}));
    const missingLinks=state.links.filter(h=>!fs.existsSync(fileURLToPath(h)));
    if(errors.length||missingLinks.length||state.overflow)throw new Error(JSON.stringify({name,errors,missingLinks,state}));
    await page.screenshot({path:path.join(__dirname,`qa_${name}_full.png`),fullPage:true});
    await page.screenshot({path:path.join(__dirname,`qa_${name}_top.png`)});
    results.push({name,width,height,horizontal_overflow:false,page_errors:errors,missing_links:missingLinks});
    await page.close();
  }
  await browser.close();
  fs.writeFileSync(path.join(__dirname,'browser_results.json'),JSON.stringify(results,null,2));
  console.log(JSON.stringify(results,null,2));
})().catch(error=>{console.error(error);process.exitCode=1;});
