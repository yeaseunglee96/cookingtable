const {chromium} = require('C:/Users/rlead/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright');
const fs = require('node:fs');
const path = require('node:path');
const {pathToFileURL, fileURLToPath} = require('node:url');

(async () => {
  const browser = await chromium.launch({headless: true});
  const results = [];
  for (const report of ['report', 'label_schema', 'resolution_quality', 'opencv_operations']) {
    for (const [view, width, height] of [['desktop', 1280, 900], ['mobile', 390, 844]]) {
      const page = await browser.newPage({viewport: {width, height}});
      const errors = [];
      page.on('pageerror', error => errors.push(error.message));
      await page.goto(pathToFileURL(path.join(__dirname, `${report}.html`)).href);
      const state = await page.evaluate(() => ({
        title: document.title,
        overflow: document.documentElement.scrollWidth > innerWidth,
        images: [...document.images].map(i => ({src: i.src, loaded: i.complete && i.naturalWidth > 0})),
        localLinks: [...document.querySelectorAll('a[href]')].map(a => a.href).filter(h => h.startsWith('file:')),
        brokenAnchors: [...document.querySelectorAll('a[href^="#"]')].filter(a => !document.querySelector(a.getAttribute('href'))).map(a => a.href),
      }));
      const missing = state.localLinks.filter(h => !fs.existsSync(fileURLToPath(new URL(h))));
      if (errors.length || missing.length || state.overflow || state.images.some(i => !i.loaded) || state.brokenAnchors.length) {
        throw new Error(JSON.stringify({report, view, errors, missing, state}));
      }
      await page.screenshot({path: path.join(__dirname, `${report}_${view}_verified.png`), fullPage: true});
      if (report === 'report' && view === 'desktop') {
        await page.locator('#goal').screenshot({path: path.join(__dirname, 'autolabel_workflow.png')});
        await page.locator('#schema').screenshot({path: path.join(__dirname, 'evidence_structure.png')});
      }
      results.push({report, view, title: state.title, imageCount: state.images.length, overflow: state.overflow, errors, missing});
      await page.close();
    }
  }
  await browser.close();
  fs.writeFileSync(path.join(__dirname, 'render_validation.json'), JSON.stringify(results, null, 2));
  console.log(JSON.stringify(results, null, 2));
})().catch(error => {console.error(error); process.exitCode = 1;});
