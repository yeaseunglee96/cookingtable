const {rebase} = require('../../tools/dataset/path_support.cjs');
const {chromium} = require('C:/Users/rlead/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright');
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const {pathToFileURL, fileURLToPath} = require('node:url');
const root = path.resolve(__dirname, '../..');
const out = path.join(root, 'docs/handoff/session_handoff');

(async () => {
  const state = rebase(JSON.parse(fs.readFileSync(path.join(root, 'NEXT_SESSION.json'), 'utf8')));
  const snapshot = rebase(JSON.parse(fs.readFileSync(path.join(root, 'NEXT_SESSION_sources.json'), 'utf8')));
  for (const [name, digest] of Object.entries(snapshot.source_hashes)) {
    const actual = crypto.createHash('sha256').update(fs.readFileSync(path.join(root, name))).digest('hex');
    if (actual !== digest) throw new Error(`Source changed: ${name}`);
  }
  for (const artifact of state.artifacts) {
    if (!fs.existsSync(path.join(root, artifact.path))) throw new Error(`Missing ${artifact.path}`);
  }
  fs.mkdirSync(out, {recursive: true});
  const browser = await chromium.launch({headless: true});
  const results = [];
  for (const [name, width, height] of [['desktop', 1440, 1000], ['mobile', 390, 844]]) {
    const page = await browser.newPage({viewport: {width, height}});
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    await page.goto(pathToFileURL(path.join(root, 'NEXT_SESSION.html')).href);
    const layout = await page.evaluate(() => ({
      overflow: document.documentElement.scrollWidth > innerWidth,
      imagesLoaded: [...document.images].every(i => i.complete && i.naturalWidth > 0),
      brokenAnchors: [...document.querySelectorAll('a[href^="#"]')].some(a => !document.querySelector(a.getAttribute('href'))),
      fileLinks: [...document.querySelectorAll('a[href]')].map(a => a.href).filter(h => h.startsWith('file:')),
    }));
    const missing = layout.fileLinks.filter(h => !fs.existsSync(fileURLToPath(h)));
    if (errors.length || missing.length || layout.overflow || layout.brokenAnchors || !layout.imagesLoaded) {
      throw new Error(JSON.stringify({name, errors, missing, layout}));
    }
    await page.screenshot({path: path.join(out, `next_session_${name}_top.png`)});
    await page.screenshot({path: path.join(out, `next_session_${name}.png`), fullPage: true});
    results.push({name, overflow: false, imagesLoaded: true, localLinksValid: true, errors});
    await page.close();
  }
  await browser.close();
  const result = {status: 'passed', linkedArtifacts: state.artifacts.length, sourceHashesCurrent: true,
    browsers: results, noModelCalls: true};
  fs.writeFileSync(path.join(out, 'validation.json'), JSON.stringify(result, null, 2));
  console.log(JSON.stringify(result, null, 2));
})().catch(error => {console.error(error); process.exitCode = 1;});
