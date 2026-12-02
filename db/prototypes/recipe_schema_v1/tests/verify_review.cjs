const {chromium}=require('C:/Users/rlead/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright');
const fs=require('node:fs');
const path=require('node:path');
const {pathToFileURL,fileURLToPath}=require('node:url');
(async()=>{
  const project=path.dirname(__dirname);
  const browser=await chromium.launch({headless:true});
  const output=[];
  for(const [name,width,height] of [['desktop',1280,900],['mobile',390,844]]){
    const page=await browser.newPage({viewport:{width,height}});
    const errors=[];
    page.on('pageerror',e=>errors.push(e.message));
    await page.goto(pathToFileURL(path.join(project,'review.html')).href);
    const state=await page.evaluate(()=>({title:document.title,
      overflow:document.documentElement.scrollWidth>innerWidth,
      missingImages:[...document.images].filter(i=>!i.complete||!i.naturalWidth).map(i=>i.src),
      localLinks:[...document.querySelectorAll('a[href]')].map(a=>a.href).filter(a=>a.startsWith('file:')),
      rowCount:document.querySelectorAll('section table tbody tr').length,
      text:document.getElementById('review-summary').innerText}));
    const missingLinks=state.localLinks.filter(h=>!fs.existsSync(fileURLToPath(h)));
    if(errors.length||missingLinks.length||state.overflow||state.missingImages.length)throw new Error(JSON.stringify({name,errors,missingLinks,state}));
    await page.screenshot({path:path.join(__dirname,`review_${name}_full.png`),fullPage:true});
    await page.locator('#review-summary').screenshot({path:path.join(__dirname,`review_${name}_summary.png`)});
    await page.screenshot({path:path.join(__dirname,`review_${name}_top.png`)});
    await page.evaluate(()=>scrollTo(0,document.documentElement.scrollHeight-innerHeight));
    await page.screenshot({path:path.join(__dirname,`review_${name}_bottom.png`)});
    output.push({viewport:name,width,height,...state,missingLinks,errors});
    await page.close();
  }
  await browser.close();
  fs.writeFileSync(path.join(__dirname,'render_review_validation.json'),JSON.stringify(output,null,2));
  console.log(JSON.stringify(output.map(({viewport,width,height,overflow,rowCount,missingLinks,errors})=>({viewport,width,height,overflow,rowCount,missingLinks,errors})),null,2));
})().catch(error=>{console.error(error);process.exitCode=1;});
