import { createRequire } from 'node:module';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { mkdir, writeFile } from 'node:fs/promises';
const require = createRequire(import.meta.url);
const { chromium } = require('C:/Users/rlead/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright');
const root = dirname(fileURLToPath(import.meta.url));
await mkdir(join(root,'qa'), { recursive:true });
const browser = await chromium.launch({ headless:true });
const results=[];
try {
  for (const viewport of [{width:1440,height:1000},{width:390,height:844}]) {
    const page=await browser.newPage({viewport});
    await page.goto(pathToFileURL(join(root,'report.html')).href);
    await page.screenshot({path:join(root,'qa',`report-top-${viewport.width}.png`)});
    await page.screenshot({path:join(root,'qa',`report-${viewport.width}.png`),fullPage:true});
    await page.locator('.er').screenshot({path:join(root,'qa',`report-er-${viewport.width}.png`)});
    const result=await page.evaluate(()=>({
      title:document.title, bodyWidth:document.body.scrollWidth, viewport:innerWidth,
      sections:document.querySelectorAll('section').length,
      brokenAnchors:[...document.querySelectorAll('a[href^="#"]')].filter(a=>!document.getElementById(a.hash.slice(1))).map(a=>a.href),
      erColumns:getComputedStyle(document.querySelector('.er')).gridTemplateColumns,
    }));
    if(result.bodyWidth>viewport.width+1 || result.brokenAnchors.length) throw new Error(JSON.stringify(result));
    results.push({viewport,...result});
    await page.close();
  }
  await writeFile(join(root,'qa','visual_check.json'),JSON.stringify({status:'passed',results},null,2)+'\n');
  process.stdout.write(JSON.stringify(results,null,2)+'\n');
} finally {await browser.close();}
