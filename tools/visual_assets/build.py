"""문서 근거가 고정된 SVG 에셋 초안. Pretendard 부분 글꼴을 각 SVG에 내장합니다."""
from pathlib import Path
import argparse,base64,hashlib,io,json,textwrap
from xml.sax.saxutils import escape
from fontTools import subset
from fontTools.ttLib import TTFont
ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'tools/admin_dashboard/assets/visual-library'
INK='#232522';MUTED='#62655f';LINE='#c6cbc2';SURFACE='#f5f5f3';ACCENT='#e8672d'
def font():
 f=TTFont(ROOT/'tools/admin_dashboard/assets/PretendardVariable.woff2',recalcTimestamp=False);options=subset.Options();s=subset.Subsetter(options=options)
 corpus=Path(__file__).read_text(encoding='utf-8')+(ROOT/'tools/visual_assets/catalog.json').read_text(encoding='utf-8')
 s.populate(text=corpus);s.subset(f);f.flavor='woff2';stream=io.BytesIO();f.save(stream);return base64.b64encode(stream.getvalue()).decode()
def text(x,y,value,size=22,color=INK,weight=400,anchor='start'):
 return f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" font-weight="{weight}" text-anchor="{anchor}">{escape(value)}</text>'
def box(x,y,w,h,title,lines=(),tag=None):
 out=f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="22" fill="{SURFACE}" stroke="#e1e3dd"/>'
 if tag:out+=text(x+24,y+34,tag,15,MUTED)
 out+=text(x+24,y+(72 if tag else 42),title,23,weight=550)
 for i,line in enumerate(lines):out+=text(x+24,y+(108 if tag else 80)+i*30,line,18,MUTED)
 return out
def arrow(d,label=None,x=0,y=0):
 return f'<path class="flow-line" d="{d}" fill="none" stroke="{LINE}" stroke-width="1.6" marker-end="url(#arrow)"/>'+ (text(x,y,label,16,MUTED,'400','middle') if label else '')
def glyph(cx,cy,kind):
 if kind=='target':return ''.join(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{LINE}"/>' for r in [32,20,8])+f'<circle cx="{cx}" cy="{cy}" r="3" fill="{ACCENT}"/>'
 if kind=='frame':return f'<rect x="{cx-40}" y="{cy-27}" width="80" height="54" rx="9" fill="none" stroke="{LINE}"/><path d="M{cx-24} {cy+13}l18-22 18 15 10-12" fill="none" stroke="{LINE}"/>'
 if kind=='read':return f'<rect x="{cx-40}" y="{cy-28}" width="80" height="56" rx="9" fill="none" stroke="{LINE}"/>'+''.join(f'<path d="M{cx-25} {cy+j}h50" stroke="{LINE}"/>' for j in [-12,0,12])
 return f'<path d="M{cx-40} {cy}h80M{cx-20} {cy-15}v30M{cx+20} {cy-15}v30" stroke="{LINE}"/><circle cx="{cx}" cy="{cy}" r="4" fill="{ACCENT}"/>'
def asset(code,revision):
 if revision=='v2':return revised_asset(code)
 if code=='pipeline':
  title='영상 분석 단계의 역할';subtitle='단계의 설계 설명 · 현재 구현이나 실행 완료를 나타내지 않습니다.'
  names=[('S1','변화 후보 찾기','어디가 달라졌나','target'),('S2','프레임 선별','무엇을 볼까','frame'),('S3','VLM 판독','화면에 무엇이 있나','read'),('S4','구간·경계 정리','어디서 나눌까','timeline')]
  body=''
  for i,(tag,name,desc,icon) in enumerate(names):
   x=50+i*285;body+=box(x,240,245,280,name,[desc],tag)+glyph(x+122,445,icon)
   if i<3:body+=arrow(f'M{x+247} 380h34')
  footer='변화 탐지 · 프레임 선택 · 의미 판독 · 경계 산출은 서로 다른 역할입니다.'
 elif code=='context':
  title='한 장씩 보되, 관찰의 맥락은 이어가기';subtitle='문맥 전달 방식의 설명 · 특정 영상의 품질이나 성능 결과가 아닙니다.';body=''
  for i in range(3):
   x=70+i*390;label=['프레임 t','프레임 t+1','프레임 t+2'][i]
   body+=box(x,200,280,135,label,['초당 1장'])+glyph(x+220,264,'frame')
   body+=arrow(f'M{x+140} 340v48')+box(x,400,280,140,'이번 관찰',['장면 설명 + 요약'])
   if i<2:body+=arrow(f'M{x+283} 465h104','요약',x+335,448)
  footer='이전 라벨만으로 보이지 않는 내용을 추정하지 않습니다. 현재 프레임을 함께 봅니다.'
 elif code=='comparison':
  title='방법은 달라도, 평가의 기준은 같게';subtitle='연구 비교 관계의 설명 · 실제 점수나 우열을 표시하지 않습니다.'
  body=box(40,280,250,190,'같은 입력·정답',['자료·라벨 고정'])+box(400,210,230,120,'방법 A',['예측 A'])+box(400,440,230,120,'방법 B',['예측 B'])+box(760,285,250,190,'같은 평가 기준',['같은 정답으로 평가'])
  body+=arrow('M293 375H340V270H395')+arrow('M340 375V500H395')+arrow('M634 270H700V360H755')+arrow('M634 500H700V400H755')+arrow('M1014 375H1060')
  body+=text(1080,355,'점수 A',19)+text(1080,400,'점수 B',19)
  footer='조건이 맞는지 먼저 확인합니다. 방법·모델·예측 수가 다르다는 이유만으로 비교를 막지 않습니다.'
 elif code=='review':
  title='AI 초안과 사람 검수는 다른 상태';subtitle='일반 사람 검수 수집 경로 · AI100의 별도 승인된 AI 참조 정책은 제외합니다.'
  body=box(55,245,290,270,'AI가 만든 초안',['reviewed: false','아직 사람 미검수'])+box(455,245,290,270,'사람이 구간별 확인',['직접 읽고 조정','검수 여부를 표시'])+box(855,245,290,270,'검수된 구간',['reviewed: true','확인한 구간만 수집'])
  body+=arrow('M350 380H450')+arrow('M750 380H850')
  body+=glyph(200,445,'read')+f'<rect x="585" y="423" width="30" height="30" rx="5" fill="none" stroke="{LINE}"/>'
  body+=f'<rect x="985" y="423" width="30" height="30" rx="5" fill="none" stroke="{LINE}"/><path d="m991 437 7 8 12-17" fill="none" stroke="{ACCENT}" stroke-width="2"/>'
  footer='작성자 이름이나 영상 전체 완료 표시만으로 개별 구간의 검수를 대신하지 않습니다.'
 else:raise ValueError(code)
 return title,subtitle,body,footer
def phase(body,n,label):return f'<g data-step="{n}" data-label="{escape(label)}">{body}</g>'
def video_symbol(cx,cy,scale=1):
 return f'<g transform="translate({cx} {cy}) scale({scale})"><rect x="-37" y="-25" width="74" height="50" rx="8" fill="none" stroke="{LINE}"/><path d="m-8 -11 22 11-22 11Z" fill="none" stroke="{LINE}"/></g>'
def revised_asset(code):
 if code=='pipeline':
  title='영상 분석 단계의 역할';subtitle='네 역할의 설계 설명 · 구현 모델이나 현재 실행 상태는 표시하지 않습니다.';body=''
  names=[('S1','변화 후보 찾기',['어디가 달라졌나'],'target','변화 지점'),('S2','프레임 선별',['무엇을 볼까'],'frame','영상 프레임'),('S3','VLM 판독',['시각·언어 모델','장면의 내용을 설명'],'read','장면 설명'),('S4','구간·경계 정리',['어디서 나눌까'],'timeline','시간 경계')]
  for i,(tag,name,lines,icon,caption) in enumerate(names):
   x=50+i*285;node=box(x,240,245,290,name,lines,tag)
   node+=(video_symbol(x+122,445) if icon=='frame' else glyph(x+122,445,icon))+text(x+122,505,caption,16,MUTED,anchor='middle')
   if i<3:node+=arrow(f'M{x+247} 385h34')
   body+=phase(node,i+1,name)
  footer='변화 탐지와 의미 판독은 다른 역할입니다. 실제 알고리즘·모델명은 이 그림의 범위가 아닙니다.'
 elif code=='context':
  title='현재 이미지와 이전 관찰을 함께 보기';subtitle='초당 1장 관찰의 문맥 전달 방식 · 실제 영상의 결과나 성능이 아닙니다.';body=''
  for i in range(3):
   x=70+i*390;label=['현재 프레임 t','현재 프레임 t+1','현재 프레임 t+2'][i]
   node=box(x,200,280,135,label,['영상 프레임 · 초당 1장'])+video_symbol(x+230,310,.65)
   node+=arrow(f'M{x+140} 340v48')+box(x,400,280,165,'이번 관찰',['현재 이미지'+(' + 이전 요약' if i else ''),'장면 설명·새 요약'])
   if i<2:node+=arrow(f'M{x+283} 485h104','요약 전달',x+335,467)
   body+=phase(node,i+1,label)
  footer='현재 이미지를 반드시 함께 봅니다. 이전 라벨만으로 안 보이는 내용을 단정하지 않습니다.'
 elif code=='comparison':
  title='예측 입력과 평가 정답의 경로를 분리';subtitle='두 방법을 같은 기준으로 비교하는 설계 · 실제 점수·우열은 표시하지 않습니다.'
  body=phase(box(40,210,250,150,'같은 영상 입력',['예측에 사용할 자료'])+arrow('M294 285H350V258H395')+arrow('M350 285V458H395'),1,'같은 입력')
  body+=phase(box(400,200,240,120,'방법 A',['예측 결과 A'])+box(400,400,240,120,'방법 B',['예측 결과 B'])+arrow('M644 258H730V350H805')+arrow('M644 458H710V390H805'),2,'방법별 예측')
  truth=box(40,500,250,115,'고정한 정답',['평가에만 사용'])
  truth+=arrow('M294 555H755V445H805','정답은 평가에만 전달',525,580).replace('stroke-width="1.6"','stroke-width="1.6" stroke-dasharray="5 5"')
  body+=phase(truth+box(810,300,310,180,'같은 평가 기준',['두 예측을 각각 평가','같은 정답·같은 평가 규칙']),3,'공통 기준으로 평가')
  body+=phase(arrow('M965 484v26')+text(965,535,'점수 A / 점수 B',23,anchor='middle')+text(965,567,'실제 값은 표시하지 않음',16,MUTED,anchor='middle'),4,'방법별 결과')
  footer='방법 A·B에는 같은 영상만 제공합니다. 정답은 예측 방법이 아니라 평가 단계로 보냅니다.'
 elif code=='review':
  title='조리 영상 구간: AI 초안에서 검수 자료로';subtitle='일반 수집 경로 · AI100의 별도 승인 AI 참조 정책은 이 그림의 범위 밖입니다.'
  items=[('AI가 만든 구간 초안',['reviewed: false','아직 사람 미검수'],'미검수 상태'),('사람이 구간별 검수',['구간 경계·설명 확인','개별 구간의 검수 표시'],'사람의 확인'),('검수 구간만 수집',['reviewed: true','확인한 구간만 수집'],'검수된 상태')]
  body=''
  for i,(name,lines,label) in enumerate(items):
   x=55+i*400;node=box(x,245,290,285,name,lines)
   if i==0:node+=glyph(x+145,455,'timeline')
   else:
    node+=f'<rect x="{x+130}" y="433" width="30" height="30" rx="5" fill="none" stroke="{LINE}"/>'
    if i==2:node+=f'<path d="m{x+136} 447 7 8 12-17" fill="none" stroke="{ACCENT}" stroke-width="2"/>'
   node+=text(x+145,506,label+'의 예시',16,MUTED,anchor='middle')
   if i<2:node+=arrow(f'M{x+295} 380h100')
   body+=phase(node,i+1,name)
  footer='조리 영상의 구간·경계를 검수합니다. 작성자 이름이나 영상 전체 완료 표시로 대신하지 않습니다.'
 else:raise ValueError(code)
 return title,subtitle,body,footer
def build(revision):
 encoded=font();catalog=json.loads((ROOT/'tools/visual_assets/catalog.json').read_text(encoding='utf-8'))
 for item in catalog['assets']:
  if item['priority']!='P0':continue
  code=item['id'];title,subtitle,body,footer=asset(code,revision)
  svg=f'''<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="760" viewBox="0 0 1200 760" role="img" aria-labelledby="title desc">
<title id="title">{escape(title)}</title><desc id="desc">{escape(subtitle)}</desc>
<defs><style>@font-face{{font-family:Pretendard;src:url(data:font/woff2;base64,{encoded}) format('woff2');font-weight:100 900}}text{{font-family:Pretendard,sans-serif}}</style><marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M1 1 9 5 1 9" fill="none" stroke="{LINE}"/></marker></defs>
<rect width="1200" height="760" fill="white"/>{text(50,58,'ROBOTABLE · 설명 에셋',14,MUTED)}{text(50,116,title,36,weight=550)}{text(50,154,subtitle,17,MUTED)}
<path d="M50 182H1150" stroke="#e1e3dd"/>{body}<path d="M50 645H1150" stroke="#e1e3dd"/>{''.join(text(50,676+i*22,line,17,MUTED) for i,line in enumerate(textwrap.wrap(footer,width=64)))}{text(50,735,'설명용 도식 · 실제 실행·완료·진행률을 나타내지 않습니다.',15,MUTED)}
</svg>'''
  p=OUT/code/f'{revision}.svg';p.parent.mkdir(parents=True,exist_ok=True)
  if p.exists():
   if p.read_bytes()!=svg.encode():raise RuntimeError('기존 버전을 덮어쓰지 않습니다: '+str(p))
  else:p.write_bytes(svg.encode())
  print(code,revision,'SVG',hashlib.sha256(svg.encode()).hexdigest()[:12])
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--revision',choices=['v1','v2'],required=True);build(p.parse_args().revision)
