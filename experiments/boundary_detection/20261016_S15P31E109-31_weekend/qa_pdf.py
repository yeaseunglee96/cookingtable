"""Render every guide page and check text bounds/overlap before delivery."""
import json
from pathlib import Path
import fitz
from PIL import Image,ImageDraw
from build_guide import OUT,METHODS
def main():
    qa=OUT.parent.parent/'qa';qa.mkdir(exist_ok=True);doc=fitz.open(OUT);issues=[];pages=[]
    sheet=Image.new('RGB',(1600,((len(doc)+3)//4)*300),'#dfe5ee')
    alltext=''
    for i,page in enumerate(doc):
        pix=page.get_pixmap(matrix=fitz.Matrix(1.2,1.2));pix.save(qa/f'page_{i+1:02d}.png');alltext+=page.get_text()
        thumb=page.get_pixmap(matrix=fitz.Matrix(.4,.4));image=Image.frombytes('RGB',[thumb.width,thumb.height],thumb.samples);sheet.paste(image,(i%4*400,i//4*300))
        spans=[s for b in page.get_text('dict')['blocks'] if 'lines' in b for l in b['lines'] for s in l['spans']]
        for j,s in enumerate(spans):
            x0,y0,x1,y1=s['bbox']
            if x0<25 or x1>935 or y0<5 or y1>674:issues.append({'page':i+1,'type':'outside_page_margins','text':s['text']})
            for t in spans[j+1:]:
                a,b,c,d=t['bbox'];width=min(x1,c)-max(x0,a);height=min(y1,d)-max(y0,b)
                if width>2 and height>2:issues.append({'page':i+1,'type':'overlapping_text','a':s['text'],'b':t['text']})
        pages.append({'page':i+1,'characters':len(page.get_text()),'rendered':True})
    for m in METHODS:
        if m['title'] not in alltext:issues.append({'type':'missing_method_title','title':m['title']})
    sheet.save(qa/'contact.png');report={'pages':len(doc),'all_pages_rendered':True,'issues':issues,'page_details':pages}
    (qa/'qa_report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps({'pages':len(doc),'issues':issues},ensure_ascii=False))
    if issues:raise SystemExit(1)
if __name__=='__main__':main()
