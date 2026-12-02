"""독립 Edge에서 보고서 글꼴·반응형·페이지 넘침과 스크린샷을 확인한다."""
import json
from pathlib import Path
from playwright.sync_api import sync_playwright

root = Path(__file__).resolve().parent
url = (root / "로보터블_앱과검수_밤사이작업_20261112.html").as_uri()
results = []
with sync_playwright() as p:
    browser = p.chromium.launch(channel="msedge", headless=True)
    for name, width, height in [("desktop", 1440, 1000), ("mobile", 390, 844)]:
        page = browser.new_page(viewport={"width": width, "height": height})
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(url)
        page.evaluate("document.fonts.ready")
        result = page.evaluate("""() => ({
          font: getComputedStyle(document.body).fontFamily,
          embeddedFontLoaded: document.fonts.check('400 16px "LINE Seed KR"') && document.fonts.check('700 16px "LINE Seed KR"'),
          horizontalOverflow: document.documentElement.scrollWidth > innerWidth,
          spreads: [...document.querySelectorAll('.spread')].map(e => ({columns:getComputedStyle(e).gridTemplateColumns, height:e.getBoundingClientRect().height})),
          placeholders: document.body.innerText.includes('{{')
        })""")
        for i, spread in enumerate(page.locator(".spread").all()):
            spread.screenshot(path=str(root / f"{name}-{i+1}.png"))
        result.update(viewport={"width":width,"height":height}, name=name, pageErrors=errors)
        results.append(result)
        page.close()
    browser.close()
(root / "render-verification.json").write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding="utf-8")
print(json.dumps(results,ensure_ascii=False))
if any(x["horizontalOverflow"] or x["placeholders"] or x["pageErrors"] or not x["embeddedFontLoaded"] for x in results):
    raise SystemExit(1)
