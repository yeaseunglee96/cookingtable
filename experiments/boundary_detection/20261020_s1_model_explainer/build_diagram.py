"""Deterministic Pretendard PNG and editable SVG of the actual small S1."""
from pathlib import Path
from base64 import b64encode
from html import escape
import math,json,hashlib
from PIL import Image,ImageDraw,ImageFont
HERE=Path(__file__).resolve().parent; ROOT=HERE.parents[2]
fonts=ROOT.parent/'review-output/report-system-five-20261019/fonts'
W,H=2400,1480
im=Image.new('RGB',(W,H),'#090b0d');d=ImageDraw.Draw(im)
p=['<svg xmlns="http://www.w3.org/2000/svg" width="2400" height="1480" viewBox="0 0 2400 1480"><title>소형 차분·벡터 결합 S1의 실제 내부 흐름</title><desc>고정 MobileNet과 차분 특징을 이어 붙여 사람 검수 경계로 TCN만 학습하고 두 시드의 점수 평균을 고정 S2에 전달한다. 좁은 경계 학습 목표의 불확실성 대응은 미적용 상태다.</desc><defs><style>']
for weight,name in [(400,'Regular'),(700,'Bold')]:
    data=b64encode((fonts/f'Pretendard-{name}.woff2').read_bytes()).decode()
    p.append(f"@font-face{{font-family:Pretendard;src:url(data:font/woff2;base64,{data}) format('woff2');font-weight:{weight}}}")
p.append('text{font-family:Pretendard,sans-serif}</style></defs><rect width="2400" height="1480" fill="#090b0d"/>')
FG='#eceff0';SUB='#a4adb4';MINT='#a2dbcc';GOLD='#e5c491'
def text(x,y,s,size=27,color=FG,bold=False):
    font=ImageFont.truetype(str(fonts/f"Pretendard-{'Bold' if bold else 'Regular'}.ttf"),size)
    d.text((x,y),s,font=font,fill=color,anchor='lt')
    p.append(f'<text x="{x}" y="{y+size*.83}" font-size="{size}" font-weight="{700 if bold else 400}" fill="{color}">{escape(s)}</text>')
def box(x,y,w,h,mint=False):
    fill='#12201e' if mint else '#111619';stroke='#41685e' if mint else '#343d43'
    d.rounded_rectangle((x,y,x+w,y+h),radius=20,fill=fill,outline=stroke,width=2)
    p.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="20" fill="{fill}" stroke="{stroke}" stroke-width="2"/>')
def line(points,color=SUB,width=3,arrow=False,dashed=False):
    if dashed:
        for a,b in zip(points,points[1:]):
            length=math.dist(a,b)
            for t in range(0,int(length),17):
                end=min(t+9,length);d.line([(a[0]+(b[0]-a[0])*u/length,a[1]+(b[1]-a[1])*u/length) for u in [t,end]],fill=color,width=width)
    else:d.line(points,fill=color,width=width)
    p.append('<polyline points="'+' '.join(f'{x},{y}' for x,y in points)+f'" fill="none" stroke="{color}" stroke-width="{width}"'+(' stroke-dasharray="9 8"' if dashed else '')+'/>')
    if arrow:
        a,b=points[-2:];angle=math.atan2(b[1]-a[1],b[0]-a[0])
        pts=[b,(b[0]-13*math.cos(angle-.5),b[1]-13*math.sin(angle-.5)),(b[0]-13*math.cos(angle+.5),b[1]-13*math.sin(angle+.5))]
        d.polygon(pts,fill=color);p.append('<polygon points="'+' '.join(f'{x},{y}' for x,y in pts)+f'" fill="{color}"/>')
def lines(x,y,items,size=27,color=SUB,gap=43):
    for i,s in enumerate(items):text(x,y+i*gap,s,size,color)
text(75,67,'소형 결합 모델은 무엇을 결합하나?',58,FG,True)
text(77,151,'픽셀·색 변화 + 작은 이미지 인코더의 특징  →  시간 흐름을 보는 경계 점수 모델',32,SUB)
text(77,213,'실제 구현 기준  ·  MobileNetV3-small + 차분 특징 + TCN  ·  전체 약 104만 파라미터',26,MINT)
# Input and two parallel branches.
box(75,455,220,300);text(102,490,'01  영상',33,FG,True)
lines(102,551,['전체를 2fps로','0.5초마다 1장','224×224','전체 화면 유지'],26)
line([(295,603),(330,603),(330,403),(365,403)],arrow=True)
line([(330,603),(330,729),(365,729)],arrow=True)
box(365,285,450,240);text(395,316,'02A  차분 특징',33,FG,True)
lines(395,373,['밝기 · 4×4 영역 · RGB · HSV','0.5 / 1 / 2 / 4 / 8초 전과 비교','얼마나 달라졌는가?'],27)
text(395,496,'직접 계산하는 325개 값',22,MINT)
box(365,590,450,300);text(395,622,'02B  이미지 벡터',33,FG,True)
text(395,681,'MobileNetV3-small',29,FG,True)
lines(395,730,['사전학습 인코더 고정 · 재학습 안 함','프레임 특징 + 인접 변화 + 과거 비교','픽셀 비교와 다른 시각 특징 제공'],25,gap=43)
text(395,850,'인코더 576차원 → 파생 특징 1,157개',24,MINT)
# Fuse.
line([(815,403),(850,403),(850,603),(890,603)],arrow=True)
line([(815,729),(850,729),(850,603)],arrow=False)
box(890,455,220,300);text(918,490,'03  결합',33,FG,True)
lines(918,553,['두 특징을','옆으로 이어 붙임','325 + 1,157','총 1,482개 값'],26)
# Temporal scoring.
line([(1110,603),(1180,603)],arrow=True)
box(1180,455,320,300,True);text(1208,490,'04  TCN 학습',33,FG,True)
lines(1208,553,['앞뒤 시점의 흐름 비교','작은 시간축 신경망','검수 경계로 head 학습','2개 시드 점수 평균'],27)
line([(1500,603),(1570,603)],arrow=True)
box(1570,455,210,300);text(1596,490,'05  S1',33,FG,True)
lines(1596,551,['0.5초마다','관측 우선도','점수 출력'],27)
line([(1597,730),(1620,714),(1641,735),(1663,680),(1685,721),(1704,703),(1734,732)],MINT,3)
line([(1780,603),(1850,603)],arrow=True)
box(1850,455,220,300);text(1877,490,'06  S2',33,FG,True)
lines(1877,553,['고정 선택 규칙','점수 + 프레임 예산','전후 프레임 선택','정답 라벨 안 읽음'],25)
line([(2070,603),(2140,603)],arrow=True)
box(2140,455,190,300);text(2163,490,'07  관측',31,FG,True)
lines(2163,551,['선택 시각 목록','중복 프레임 제거','예산만큼 전달'],24)
text(2163,710,'최종 단계명은 없음',20,MINT)
# Supervision strip and caveat.
box(890,960,610,220,True);text(920,989,'학습할 때만: 사람이 체크한 경계',30,FG,True)
lines(920,1041,['경계를 ±0.5초로 감싸는 중심 시점 → 양성','그 외 검수 구간의 시점 → 약한 음성','정답은 TCN 학습에만 전달 · 추론 때 사용 안 함'],25,gap=42)
line([(1340,960),(1340,785)],MINT,3,arrow=True,dashed=True)
box(1570,960,760,220);text(1600,989,'중요한 한계: 경계 시각의 불확실성',30,GOLD,True)
lines(1600,1041,['TCN이 앞뒤를 봐도, 정답 시각을 좁게 주는 문제는 별개다.','사람 간 1~3초 차이·전환 구간 폭에 대한 별도 대응은 아직 없다.','현재 A 개선은 전환 의미를 이해했다는 증거가 아니다.'],25,gap=42)
text(75,1001,'결합은 “두 LLM을 합침”이 아니다.',28,FG,True)
lines(75,1051,['직접 계산한 변화 값과 작은 인코더 특징을','한 시계열 입력으로 묶고, 작은 head만 학습한다.'],27)
# Comparison footer.
line([(75,1245),(2330,1245)],'#343d43',2)
text(75,1280,'비학습 비교군',28,FG,True)
text(340,1280,'DINOv2-base → RBF 유사도 + PELT → 경계 후보',28,SUB)
text(75,1340,'큰 결합 비교군',28,FG,True)
text(340,1340,'차분 + DINOv2-base 벡터 → TCN → 동일 S2  /  약 8,672만 파라미터',28,SUB)
text(75,1410,'Pretendard  ·  S15P31E109-99  ·  2026-10-20  ·  이미지 인코더는 고정 / 요리 경계로 학습한 것은 TCN head',23,MINT)
p.append('</svg>')
(HERE/'small-fusion-pipeline.svg').write_text('\n'.join(p),encoding='utf-8')
im.save(HERE/'small-fusion-pipeline.png')
print(json.dumps({'status':'rendered','size':[W,H],'font':'Pretendard','png_bytes':(HERE/'small-fusion-pipeline.png').stat().st_size}))

