// 만든 발표 HTML을 실제 브라우저로 열어 확인합니다. 저장소 루트에서:
//   node docs/templates/presentation/verify.cjs <덱.html> [--shots <폴더>]
// Playwright와 Edge(또는 Chromium)가 필요합니다. 없으면 종료 코드 2로 끝나며, 그때는 확인하지 않은 것입니다.
// 확인: 모든 장이 1280×720 안에 들어감, Pretendard 적용, 외부 요청 0, 키보드 넘기기·진행 표시, 셔터 전환, 움직임 줄이기, 콘솔 오류 0.
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs'), os = require('node:os'), path = require('node:path'), { pathToFileURL } = require('node:url');

const args = process.argv.slice(2), file = args[0], shots = args.includes('--shots') ? args[args.indexOf('--shots') + 1] : null;
if (!file) { console.error('usage: node verify.cjs <deck.html> [--shots dir]'); process.exit(2); }
function loadPlaywright() {
  for (const name of [process.env.PLAYWRIGHT, 'playwright', path.join(os.homedir(), '.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright')].filter(Boolean)) {
    try { return require(name); } catch { /* 다음 후보 */ }
  }
  console.error('Playwright not found: set PLAYWRIGHT=<module path>. NOT verified.'); process.exit(2);
}

(async () => {
  const { chromium } = loadPlaywright();
  const browser = await chromium.launch({ channel: process.env.BROWSER_CHANNEL || 'msedge' }).catch(() => chromium.launch());
  const url = pathToFileURL(path.resolve(file)).href;
  try {
    const page = await browser.newPage({ viewport: { width: 1280, height: 720 } }), errors = [], outside = [];
    page.on('console', m => { if (m.type() === 'error') errors.push(m.text()); });
    page.on('pageerror', e => errors.push(e.message));
    page.on('request', r => { if (!/^(file|data|blob):/.test(r.url())) outside.push(r.url()); });
    await page.goto(url);
    const total = await page.locator('.slide').count();
    assert.ok(total > 0, 'no slides');
    assert.ok(await page.evaluate(async () => { await document.fonts.ready; return document.fonts.check('16px Pretendard'); }), 'Pretendard loaded');
    if (shots) fs.mkdirSync(shots, { recursive: true });

    for (let i = 0; i < total; i++) {
      // 장 안의 모든 요소가 장 테두리 안에 있는지(넘침·잘림 없음). 노트·셔터 덮개는 제외합니다.
      const report = await page.evaluate(() => {
        const s = document.querySelector('.slide.on'), r = s.getBoundingClientRect(), bad = [];
        for (const el of s.querySelectorAll('*')) {
          if (el.closest('.notes') || el.closest('title') || el.namespaceURI === 'http://www.w3.org/2000/svg' && el.tagName !== 'svg') continue;
          const b = el.getBoundingClientRect();
          if (!b.width && !b.height) continue;
          if (b.left < r.left - 1 || b.top < r.top - 1 || b.right > r.right + 1 || b.bottom > r.bottom + 1) bad.push(el.tagName + '.' + el.className + ' ' + [b.left, b.top, b.right, b.bottom].map(Math.round));
          // 글자가 자기 칸보다 길어 가려지는 경우(말줄임 제외)
          const cs = getComputedStyle(el);
          if (el.children.length === 0 && el.textContent.trim() && cs.textOverflow !== 'ellipsis' && (el.scrollWidth > el.clientWidth + 1) && cs.overflow !== 'visible') bad.push('clipped text: ' + el.textContent.trim().slice(0, 30));
        }
        // 제목은 줄마다 한 줄: 둘째 줄이 넘쳐 세 줄이 되면 레이아웃이 아래로 밀립니다.
        for (const line of s.querySelectorAll('.ds-title > span')) { const lh = parseFloat(getComputedStyle(line).fontSize) * 1.5; if (line.getBoundingClientRect().height > lh) bad.push('title wraps: ' + line.textContent); }
        const family = getComputedStyle(s.querySelector('h1,h2') || s).fontFamily;
        return { bad, family, where: document.getElementById('where').textContent, progress: document.querySelector('#progress i').style.width };
      });
      assert.deepEqual(report.bad, [], `slide ${i + 1} overflows`);
      assert.ok(report.family.startsWith('Pretendard'), `slide ${i + 1} font ${report.family}`);
      assert.equal(report.where, `${i + 1} / ${total}`);
      assert.equal(parseFloat(report.progress).toFixed(2), ((i + 1) / total * 100).toFixed(2));
      if (shots) { await page.waitForTimeout(i && await page.$('.slide.on .c-strip') ? 4600 : 50); await page.screenshot({ path: path.join(shots, `slide-${String(i + 1).padStart(2, '0')}.png`) }); }
      if (i < total - 1) await page.keyboard.press('ArrowRight');
    }
    assert.equal(await page.evaluate(() => location.hash), '#' + total, 'hash follows the slide');
    await page.keyboard.press('Home'); assert.equal(await page.textContent('#where'), `1 / ${total}`);

    // 셔터 장: 사용자가 넘어올 때만 한 번 돌고, 사진이 모두 나옵니다.
    const shutterAt = await page.$$eval('.slide', ss => ss.findIndex(s => s.dataset.transition === 'shutter'));
    if (shutterAt >= 0) {
      const before = await page.evaluate(() => window.__deck.shutters);
      await page.evaluate(n => { location.hash = ''; }, 0);
      for (let k = 0; k < shutterAt; k++) await page.keyboard.press('ArrowRight');
      assert.equal(await page.evaluate(() => window.__deck.shutters), before + 1, 'shutter ran once on entering');
      assert.equal(await page.$eval('.c-shutter', e => e.classList.contains('go')), true);
      const n = await page.locator('.slide.on .c-strip figure').count();
      await page.waitForFunction(n => document.querySelectorAll('.slide.on .c-strip figure.out').length === n, n, { timeout: 8000 });
    }
    assert.deepEqual(outside, [], 'no network requests');
    assert.deepEqual(errors, [], 'no console errors');

    // 움직임 줄이기: 같은 장에 넘어와도 셔터가 돌지 않고, 사진은 처음부터 다 보입니다.
    if (shutterAt >= 0) {
      const still = await browser.newPage({ viewport: { width: 1280, height: 720 }, reducedMotion: 'reduce' });
      await still.goto(url + '#' + shutterAt);
      await still.keyboard.press('ArrowRight');
      assert.equal(await still.evaluate(() => window.__deck.shutters), 0, 'reduced motion: no shutter');
      assert.equal(await still.$eval('.c-shutter', e => getComputedStyle(e).display), 'none');
      assert.deepEqual(await still.$$eval('.slide.on .c-strip figure', fs => [...new Set(fs.map(f => getComputedStyle(f).opacity))]), ['1'], 'reduced motion: photos already shown');
      await still.close();
    }
    // 작은 창: 장 전체가 비율을 지키며 화면 안에 들어갑니다.
    await page.setViewportSize({ width: 800, height: 600 });
    const fit = await page.$eval('.slide.on', s => { const r = s.getBoundingClientRect(); return [r.width, r.height, r.left >= 0, r.top >= 0, r.right <= innerWidth + 1]; });
    assert.ok(Math.abs(fit[0] / fit[1] - 16 / 9) < .01 && fit.slice(2).every(Boolean), 'scaled slide fits: ' + fit);
    console.log(`verify: ${total} slides inside 1280x720, Pretendard, no external requests, keyboard + progress, shutter + photo strip, reduced motion, scaled fit, 0 console errors PASS${shots ? ' · shots ' + shots : ''}`);
  } finally { await browser.close(); }
})().catch(e => { console.error(e); process.exit(1); });
