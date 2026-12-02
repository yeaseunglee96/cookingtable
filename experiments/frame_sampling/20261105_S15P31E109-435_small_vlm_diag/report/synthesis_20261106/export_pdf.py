"""공용 P 렌더러로 정적 HTML을 만들고 A4 PDF를 출력·검사한다."""
import hashlib
import json
from pathlib import Path
import subprocess

import fitz
from playwright.sync_api import sync_playwright

HERE=Path(__file__).resolve().parent
REPO=next(p for p in HERE.parents if (p/'tools/reports/md_report/build.js').exists())
PDF_NAME='RunPod_소형VLM_증류_S4_종합보고서_20261106.pdf'
subprocess.run(['node',str(REPO/'tools/reports/md_report/check.js'),str(HERE/'report.md'),'--strict'],check=True)
subprocess.run(['node',str(REPO/'tools/reports/md_report/build.js'),str(HERE/'report.md'),'--html','--static'],check=True)
with sync_playwright() as p:
    browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
    page=browser.new_page(viewport={'width':1280,'height':960})
    errors=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.goto((HERE/'report.html').as_uri(),wait_until='load')
    page.evaluate('document.fonts.ready')
    font=page.locator('body').evaluate('(e)=>getComputedStyle(e).fontFamily')
    assert 'Pretendard' in font
    page.emulate_media(media='print',reduced_motion='reduce')
    # 숫자를 다음 줄로 쪼개지 않는 PDF 인쇄 보정. 공용 HTML은 수정하지 않는다.
    page.add_style_tag(content='@media print { .paper-body td.num { white-space: nowrap; } }')
    assert not errors,errors
    page.pdf(path=str(HERE/PDF_NAME),format='A4',prefer_css_page_size=True,print_background=True)
    browser.close()
with fitz.open(HERE/PDF_NAME) as doc:
    text='\n'.join(p.get_text() for p in doc)
    for word in ['0.607','0.381','0.675','0.658','LoRA','0.700','0.375','0.443','Luna','한계','정정']:
        assert word in text,word
    details=[]
    for i,page in enumerate(doc):
        assert len(page.get_text().strip())>50,(i,'blank page')
        outside=[]
        for word in page.get_text('words'):
            if word[0]<-1 or word[1]<-1 or word[2]>page.rect.width+1 or word[3]>page.rect.height+1:
                outside.append(word[4])
        assert not outside,(i,outside[:8])
        fonts=sorted({f[3] for f in page.get_fonts()})
        details.append(dict(page=i+1,width_pt=page.rect.width,height_pt=page.rect.height,
                            text_characters=len(page.get_text()),fonts=fonts,outside_page_words=outside))
    doc.set_metadata({**doc.metadata,'title':'RunPod 소형 VLM·증류·S4 종합 결과 보고서','author':'에이전트 작성',
                      'subject':'2026-11-06 고정 결과 분석 · Luna AI 참조 · 사람 품질 검증 전'})
    doc.saveIncr()
    preview=Path('/workspace/scratch/runpod-pdf-preview');preview.mkdir(parents=True,exist_ok=True)
    for i,page in enumerate(doc):
        page.get_pixmap(matrix=fitz.Matrix(1.2,1.2)).save(preview/f'page-{i+1:02d}.png')
checks=dict(pages=len(details),paper='A4',font=font,static=True,browser_errors=errors,
            required_text_checks=True,page_checks=details,pdf_sha256=hashlib.sha256((HERE/PDF_NAME).read_bytes()).hexdigest())
(HERE/'pdf_validation.json').write_text(json.dumps(checks,ensure_ascii=False,indent=2)+'\n')
print(json.dumps({'pdf':str(HERE/PDF_NAME),'pages':len(details),'bytes':(HERE/PDF_NAME).stat().st_size,'preview':str(preview)},ensure_ascii=False))
