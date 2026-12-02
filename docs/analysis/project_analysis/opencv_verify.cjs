const {chromium} = require('C:/Users/rlead/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright');
const path = require('node:path');
const {pathToFileURL} = require('node:url');
(async () => {
  const browser = await chromium.launch({headless:true});
  const results=[];
  for (const [name,width,height] of [['desktop',1280,900],['mobile',390,844]]) {
    const page=await browser.newPage({viewport:{width,height}});
    const errors=[];
    page.on('pageerror',e=>errors.push(e.message));
    await page.goto(pathToFileURL(path.join(__dirname,'opencv_operations.html')).href);
    await page.locator('#ratio').evaluate(el=>{el.value='50';el.dispatchEvent(new Event('input'));});
    const identical=await page.locator('#histScore').innerText();
    if (!identical.includes('= 0.00000.')) throw new Error('Histogram identical check failed');
    await page.locator('#ratio').evaluate(el=>{el.value='100';el.dispatchEvent(new Event('input'));});
    const changed=await page.locator('#histScore').innerText();
    if (!changed.includes('= 0.54120.')) throw new Error('Histogram changed check failed');
    const state=await page.evaluate(()=>({
      overflow:document.documentElement.scrollWidth>innerWidth,
      canvases:[...document.querySelectorAll('canvas')].map(c=>({id:c.id,nonblank:c.getContext('2d').getImageData(0,0,c.width,c.height).data.some((v,i)=>i%4!==3&&v!==0)})),
      title:document.title,
      links:[...document.querySelectorAll('a[href^="#"]')].every(a=>document.querySelector(a.getAttribute('href')))
    }));
    if (state.overflow || errors.length || state.canvases.some(c=>!c.nonblank) || !state.links) throw new Error(JSON.stringify({state,errors}));
    await page.screenshot({path:path.join(__dirname,`opencv_${name}.png`),fullPage:true});
    await page.locator('#ops').screenshot({path:path.join(__dirname,`opencv_operations_${name}.png`)});
    results.push({name,...state,errors});
    await page.close();
  }
  console.log(JSON.stringify(results,null,2));
  await browser.close();
})().catch(error=>{console.error(error);process.exitCode=1;});
