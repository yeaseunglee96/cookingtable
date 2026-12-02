const fs=require('node:fs');
const path=require('node:path');
const {pathToFileURL}=require('node:url');
const {chromium}=require('C:/Users/rlead/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright');
(async()=>{
  const browser=await chromium.launch({headless:true});
  try {
    const page=await browser.newPage({viewport:{width:1500,height:1200}});
    const errors=[];
    page.on('pageerror',error=>errors.push(error.message));
    await page.goto(pathToFileURL(path.join(__dirname,'report.html')).href,{waitUntil:'networkidle'});
    const routeRows=await page.locator('table').first().locator('tr').count();
    const frameRows=await page.locator('table').nth(1).locator('tr').count();
    const allImages=await page.locator('img').evaluateAll(images=>images.every(img=>img.complete&&img.naturalWidth===480&&img.naturalHeight===853));
    if(routeRows!==5||frameRows!==9||!allImages||errors.length)throw Error(JSON.stringify({routeRows,frameRows,allImages,errors}));
    await page.screenshot({path:path.join(__dirname,'report_preview.png')});
    const result={routes:4,source_frame_comparisons:8,all_480p_images_loaded:allImages,browser_errors:errors};
    fs.writeFileSync(path.join(__dirname,'report_validation.json'),JSON.stringify(result,null,2));
    console.log(JSON.stringify(result));
  } finally {await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});
