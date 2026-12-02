"""공용 P 정적 보고서를 PDF로 출력하고 글꼴·숫자·페이지 경계를 검증한다."""
import argparse,hashlib,json,subprocess
from pathlib import Path
import fitz
from playwright.sync_api import sync_playwright
HERE=Path(__file__).resolve().parent;REPO=next(p for p in HERE.parents if (p/'.git').exists())
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--pdf-name',default='S4_전용학습_결과_20261107.pdf')
parser.add_argument('--validation-name',default='pdf_validation.json')
args=parser.parse_args()
for name in (args.pdf_name,args.validation_name):
 if Path(name).name!=name:parser.error('출력 이름은 이 실험 폴더 안의 파일명이어야 합니다.')
subprocess.run(['node',str(REPO/'tools/reports/md_report/check.js'),str(HERE/'README.md'),'--strict'],check=True)
subprocess.run(['node',str(REPO/'tools/reports/md_report/build.js'),str(HERE/'README.md'),'--html','--static'],check=True)
pdf=HERE/args.pdf_name;preview=Path('/workspace/scratch/s4-report497-preview');preview.mkdir(exist_ok=True)
with sync_playwright() as p:
 browser=p.chromium.launch(executable_path='/usr/bin/chromium',headless=True,args=['--no-sandbox']);page=browser.new_page(viewport={'width':1280,'height':960});errors=[];page.on('pageerror',lambda e:errors.append(str(e)));page.set_content((HERE/'README.html').read_text(),wait_until='load');page.evaluate('document.fonts.ready');assert page.evaluate('document.fonts.check("16px Pretendard")');font=page.locator('body').evaluate('(e)=>getComputedStyle(e).fontFamily');assert 'Pretendard' in font
 desktop=page.locator('.paper-body').evaluate('(e)=>getComputedStyle(e).columnCount');page.screenshot(path=str(preview/'desktop.png'),full_page=True);page.set_viewport_size({'width':390,'height':844});mobile=page.locator('.paper-body').evaluate('(e)=>getComputedStyle(e).columnCount');page.screenshot(path=str(preview/'mobile.png'),full_page=True);assert mobile=='1';assert not errors
 page.set_viewport_size({'width':1280,'height':960});page.emulate_media(media='print',reduced_motion='reduce');page.pdf(path=str(pdf),format='A4',prefer_css_page_size=True,print_background=True);browser.close()
with fitz.open(pdf) as doc:
 text='\n'.join(p.get_text() for p in doc)
 for word in ['0.404','0.399','0.6930','172','51','9,561','S4']:assert word in text,word
 details=[]
 for i,p in enumerate(doc):
  assert p.get_text().strip();outside=[w for w in p.get_text('words') if w[0]<-1 or w[1]<-1 or w[2]>p.rect.width+1 or w[3]>p.rect.height+1];assert not outside,(i,outside[:3]);details.append({'page':i+1,'characters':len(p.get_text()),'fonts':sorted({x[3] for x in p.get_fonts()})});p.get_pixmap(matrix=fitz.Matrix(1.1,1.1)).save(preview/f'page-{i+1}.png')
 checks={'pages':len(doc),'font':font,'desktop_columns':desktop,'mobile_columns':mobile,'browser_errors':errors,'page_checks':details,'pdf_sha256':hashlib.sha256(pdf.read_bytes()).hexdigest()}
(HERE/args.validation_name).write_text(json.dumps(checks,ensure_ascii=False,indent=2));print(json.dumps({'pdf':str(pdf),'pages':checks['pages'],'bytes':pdf.stat().st_size},ensure_ascii=False))
