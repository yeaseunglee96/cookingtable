"""Render and visually inspect the actual offline HTML, without a web server."""
import json
from pathlib import Path
from playwright.sync_api import sync_playwright

OUT=Path(__file__).resolve().parent
TMP=OUT.parents[1]/'tmp/methodology-html'
errors=[]
with sync_playwright() as p:
    browser=p.chromium.launch(executable_path='C:/Program Files/Google/Chrome/Application/chrome.exe',headless=True)
    context=browser.new_context(viewport={'width':1600,'height':900},device_scale_factor=1,offline=True)
    page=context.new_page()
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.goto((OUT/'index.html').as_uri(),wait_until='load')
    page.evaluate('document.fonts.ready')
    assert page.evaluate("document.fonts.check('30px Pretendard')")
    assert page.evaluate("document.fonts.size")>=1
    assert page.locator('.slide').count()==7
    assert page.evaluate('Array.from(document.images).every(i=>i.complete&&i.naturalWidth>0)')
    assert page.evaluate("getComputedStyle(document.querySelector('h1')).fontFamily").startswith('Pretendard')
    page.keyboard.press('ArrowRight')
    assert page.locator('.slide.active').get_attribute('data-title')=='HSV 색 변화'
    page.keyboard.press('n');assert not page.locator('.slide.active .notes').evaluate('e=>e.hidden')
    page.keyboard.press('n')
    page.evaluate('showSlide(5)')
    assert page.locator('.slide.active .review-status').inner_text()=='완료'
    assert '전체 구간 확인' in page.locator('.slide.active .stats').inner_text()
    assert '사람 검수 구간' not in page.locator('.slide.active').inner_text()
    page.locator('[data-segment="1"]').click()
    assert '기름 넣기' in page.locator('#segment-detail').inner_text()
    page.locator('[data-segment="18"]').click()
    assert '재료 넣기' in page.locator('#segment-detail').inner_text()
    page.evaluate("document.body.classList.add('capture')")
    findings=[]
    for index in range(7):
        page.evaluate(f'showSlide({index})')
        page.screenshot(path=str(OUT/f'slide-{index+1:02d}.png'))
        findings.append(page.locator('.slide.active').evaluate('''s=>({title:s.dataset.title,
          overflow:[...s.querySelectorAll('h1,h2,p,.steps,.foot,.technical,.stats')].filter(e=>{
            const r=e.getBoundingClientRect(),p=e.closest('.paper,.visual').getBoundingClientRect();
            return r.left<p.left-1||r.right>p.right+1||r.top<p.top-1||r.bottom>p.bottom+1;
          }).map(e=>e.textContent)})'''))
    page.evaluate("document.body.classList.remove('capture')")
    page.set_viewport_size({'width':1280,'height':720});page.evaluate('showSlide(0)')
    page.screenshot(path=str(TMP/'responsive-1280.png'))
    assert not errors,errors
    assert not any(f['overflow'] for f in findings),findings
    (TMP/'validation.json').write_text(json.dumps({'offline':True,'font':'Pretendard','slides':findings,'page_errors':errors},ensure_ascii=False,indent=2),encoding='utf-8')
    browser.close()
print('PASS: offline font/images, seven slides, keyboard navigation, notes, AI timeline, bounds; PNG exports saved')
