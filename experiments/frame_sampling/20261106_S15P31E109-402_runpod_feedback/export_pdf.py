"""공용 정적 보고서를 A4 PDF로 출력하고 한글·숫자·페이지 경계를 확인한다."""
import hashlib
import json
from pathlib import Path
import subprocess
import fitz
from playwright.sync_api import sync_playwright

HERE=Path(__file__).resolve().parent
REPO=next(p for p in HERE.parents if (p/'.git').exists())
subprocess.run(['node',str(REPO/'tools/reports/md_report/check.js'),str(HERE/'README.md'),'--strict'],check=True)
subprocess.run(['node',str(REPO/'tools/reports/md_report/build.js'),str(HERE/'README.md'),'--html','--static'],check=True)
pdf=HERE/'피드백루프_실행결과_20261106.pdf'
with sync_playwright() as p:
    browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
    page=browser.new_page();page.goto((HERE/'README.html').as_uri(),wait_until='load');page.evaluate('document.fonts.ready')
    font=page.locator('body').evaluate('(e)=>getComputedStyle(e).fontFamily');assert 'Pretendard' in font
    page.emulate_media(media='print',reduced_motion='reduce')
    page.add_style_tag(content='@media print { .paper-body td.num { white-space: nowrap; } }')
    page.pdf(path=str(pdf),format='A4',prefer_css_page_size=True,print_background=True);browser.close()
with fitz.open(pdf) as d:
    text='\n'.join(p.get_text() for p in d)
    for word in ['S4','0.3699','미계산','72','121']:assert word in text,word
    details=[]
    for i,p in enumerate(d):
        assert p.get_text().strip()
        assert not [w for w in p.get_text('words') if w[0]<-1 or w[1]<-1 or w[2]>p.rect.width+1 or w[3]>p.rect.height+1]
        details.append({'page':i+1,'characters':len(p.get_text()),'fonts':sorted({x[3] for x in p.get_fonts()})})
    checks={'pages':len(d),'font':font,'page_checks':details,'pdf_sha256':hashlib.sha256(pdf.read_bytes()).hexdigest()}
    preview=Path('/workspace/scratch/feedback-final-preview');preview.mkdir(exist_ok=True)
    for i,p in enumerate(d):p.get_pixmap(matrix=fitz.Matrix(1.2,1.2)).save(preview/f'page-{i+1}.png')
(HERE/'pdf_validation.json').write_text(json.dumps(checks,ensure_ascii=False,indent=2)+'\n')
print(json.dumps({'pdf':str(pdf),'pages':checks['pages'],'bytes':pdf.stat().st_size},ensure_ascii=False))
