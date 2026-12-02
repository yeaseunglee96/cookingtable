const fs = require('node:fs');
const path = require('node:path');
const {pathToFileURL} = require('node:url');
const {chromium} = require('C:/Users/rlead/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright');
(async () => {
  const browser = await chromium.launch({headless:true});
  try {
  const page = await browser.newPage({viewport:{width:1480,height:1480}});
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  await page.goto(pathToFileURL(path.join(__dirname,'report.html')).href);
  const initialExamples = await page.locator('article').count();
  if (await page.locator('table').first().locator('tbody tr').count() !== 8) throw new Error('Expected eight conditions');
  await page.screenshot({path:path.join(__dirname,'report_summary.png')});
  await page.selectOption('#condition','fhd_32');
  await page.selectOption('#repeat','1');
  const missingExamples = await page.locator('article').count();
  if (missingExamples !== 64) throw new Error('Failed call must display 64 missing rows');
  await page.selectOption('#condition','qhd_8');
  await page.selectOption('#repeat','1');
  await page.uncheck('#differences');
  if (await page.locator('article').count() !== 64) throw new Error('Expected complete frame comparison');
  await page.locator('article').first().scrollIntoViewIfNeeded();
  await page.screenshot({path:path.join(__dirname,'report_comparison.png')});
  const loaded = await page.locator('article img').first().evaluate(img => img.complete && img.naturalWidth>0);
  if (!loaded || errors.length) throw new Error(JSON.stringify({loaded,errors}));
  const validation = {condition_rows:8,initial_examples:initialExamples,missing_rows_visible:missingExamples,
    all_frame_comparison_rows:64,source_images_loaded:loaded,browser_errors:errors};
  fs.writeFileSync(path.join(__dirname,'report_validation.json'),JSON.stringify(validation,null,2));
  console.log(JSON.stringify(validation));
  } finally {
    await browser.close();
  }
})().catch(error => {console.error(error);process.exitCode=1;});
