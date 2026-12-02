"""Rebuild deterministic PNG and self-contained SVG. Requires Pillow."""
from pathlib import Path
import base64, html, math, shutil
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
WORKSPACE = ROOT.parent
FONTS = HERE / 'fonts'
if not (FONTS / 'Pretendard-Regular.ttf').exists():
    FONTS = WORKSPACE / 'review-output/report-system-five-20261019/fonts'
W, H = 2400, 2180
BG, INK, MUTED = '#F4F7FC', '#13233D', '#53627A'
BLUE, TEAL = '#2858CD', '#087F80'
im = Image.new('RGB', (W,H), BG)
d = ImageDraw.Draw(im)
svg = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">']
css=[]
for weight, name in [(400,'Regular'),(700,'Bold')]:
    data=base64.b64encode((FONTS/f'Pretendard-{name}.woff2').read_bytes()).decode()
    css.append(f"@font-face{{font-family:Pretendard;font-weight:{weight};src:url(data:font/woff2;base64,{data}) format('woff2')}}")
svg.append('<style>'+''.join(css)+'</style>')
def rect(x,y,w,h,fill,r=20,stroke=None):
    d.rounded_rectangle((x,y,x+w,y+h),radius=r,fill=fill,outline=stroke,width=2)
    svg.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{fill}"'+(f' stroke="{stroke}" stroke-width="2"' if stroke else '')+'/>')
def text(x,y,s,size=30,color=INK,bold=False):
    f=ImageFont.truetype(str(FONTS/f'Pretendard-{"Bold" if bold else "Regular"}.ttf'),size)
    d.text((x,y),s,font=f,fill=color,anchor='lt')
    svg.append(f'<text x="{x}" y="{y}" dominant-baseline="text-before-edge" font-family="Pretendard" font-weight="{700 if bold else 400}" font-size="{size}" fill="{color}">{html.escape(s)}</text>')
def line(x1,y1,x2,y2,color=MUTED,width=3):
    d.line((x1,y1,x2,y2),fill=color,width=width)
    svg.append(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{color}" stroke-width="{width}"/>')
def arrow(x1,y1,x2,y2,color=MUTED):
    line(x1,y1,x2,y2,color,4)
    a=math.atan2(y2-y1,x2-x1)
    pts=[(x2,y2),(x2-15*math.cos(a-.5),y2-15*math.sin(a-.5)),(x2-15*math.cos(a+.5),y2-15*math.sin(a+.5))]
    d.polygon(pts,fill=color)
    svg.append('<polygon points="'+' '.join(f'{x},{y}' for x,y in pts)+f'" fill="{color}"/>')
def stage(x,y,n,title,sub,color,width=990):
    rect(x,y,width,110,'#FFFFFF',16,'#DCE4F1')
    rect(x+20,y+23,54,54,color,14)
    text(x+35,y+33,str(n),30,'#FFFFFF',True)
    text(x+94,y+20,title,34,INK,True)
    text(x+94,y+67,sub,26,MUTED)

rect(0,0,W,H,BG,0)
text(90,55,'ROBOTABLE  /  S1 방법 비교',26,BLUE,True)
text(90,102,'TCN과 KTS, 무엇이 다른가?',70,INK,True)
text(92,195,'Gemma는 영상의 특징을 추출하고, TCN·KTS는 시간축에서 경계를 찾습니다.',34,MUTED)

rect(90,270,2220,185,'#E8EEFC',24)
text(125,300,'공통 출발점',26,BLUE,True)
for x,title,sub in [(360,'조리 영상','프레임 샘플링'),(970,'고정 특징 추출기','Gemma 또는 MobileNet'),(1650,'시간순 특징 벡터','z₀, z₁, …, zₜ')]:
    text(x,306,title,36,INK,True); text(x,365,sub,29,MUTED)
arrow(680,350,900,350,BLUE); arrow(1405,350,1570,350,BLUE)
text(125,414,'이번 TCN 실험은 기존 1fps 캐시를 사용하며, Gemma 인코더를 새로 학습하지 않습니다.',26,MUTED)

for x,c,title,sub in [(90,BLUE,'KTS','Kernel Temporal Segmentation  ·  특징 유사도로 구간 분할'),(1230,TEAL,'TCN','Temporal Convolutional Network  ·  라벨로 경계 점수 학습')]:
    rect(x,495,1080,1135,'#FFFFFF',28)
    rect(x,495,1080,143,c,28)
    text(x+36,521,title,52,'#FFFFFF',True)
    text(x+36,591,sub,27,'#FFFFFF')

stage(135,670,1,'시점 간 유사도 행렬','선형 커널: K(i,j) = zᵢ · zⱼ',BLUE)
# illustrative kernel heatmap
for i in range(12):
    for j in range(12):
        fill='#496FD1' if i//4==j//4 else '#E8EEFA'
        rect(166+j*15,810+i*15,13,13,fill,1)
text(395,825,'유사한 시점은 진하게',30,INK,True)
text(395,875,'구간 내부가 비슷하도록 묶기',28,MUTED)
text(395,923,'행렬은 전체 영상의 관계를 표현',27,MUTED)
arrow(630,1010,630,1040,BLUE)
stage(135,1055,2,'동적계획법으로 분할 최적화','구간 내부 산포 최소화 ↔ 구간 응집도 최대화',BLUE)
text(170,1195,'저장소 구현 조건',28,BLUE,True)
text(170,1243,'경계 k개 · 최소 구간 길이 3샘플(1fps → 3초)',28)
text(170,1290,'영상 전체를 보고 최적 분할 위치를 함께 결정',28)
arrow(630,1340,630,1370,BLUE)
stage(135,1385,3,'경계 시각을 바로 출력','분할 결과의 구간 시작점을 경계 후보로 사용',BLUE)
text(170,1522,'경계 라벨 학습 없음  ·  k / 최소 길이 설정 필요',28,BLUE,True)
text(170,1572,'시각적 변화와 조리 동작 전이는 어긋날 수 있음',27,MUTED)

stage(1275,670,1,'임베딩 + 직전 변화량','xₜ = concat(zₜ, |zₜ − zₜ₋₁|)  →  train 기준 표준화',TEAL)
rect(1275,805,990,195,'#E9F6F3',18)
text(1307,828,'학습 경로  ·  추론 전에 한 번 준비',28,TEAL,True)
text(1307,880,'개별 reviewed:true 라벨 → 경계 target(±0.5초)',28)
text(1307,926,'train: weighted BCE로 학습  /  val: checkpoint 선택',27)
text(1307,966,'test 라벨은 학습·선택에 사용하지 않음',24,MUTED)
arrow(1770,1010,1770,1040,TEAL)
stage(1275,1055,2,'학습된 비인과 TCN으로 점수 예측','1×1 projection → 잔차 Conv1D 3층 → 1×1 → sigmoid',TEAL)
text(1310,1195,'현재 Task109의 실제 구조',28,TEAL,True)
text(1310,1243,'kernel=3 · dilation=1, 2, 4 · hidden width=32',28)
text(1310,1290,'앞뒤 7초 특징 문맥 · 직전 차분까지 과거 8초',28)
arrow(1770,1340,1770,1370,TEAL)
stage(1275,1385,3,'경계 점수에서 예산만큼 후보 선택','국소 peak 우선 → 남은 시점 점수순 보충',TEAL)
text(1310,1522,'추론 때 정답 라벨 불필요  ·  학습 가중치 필요',28,TEAL,True)
text(1310,1572,'현재 구현은 미래 문맥을 보므로 실시간 인과형 아님',27,MUTED)

rect(90,1670,2220,310,'#13233D',25)
text(126,1700,'현재 Gemma–TCN 실험은 무엇을 비교하나?',38,'#FFFFFF',True)
text(126,1765,'Gemma 특징 + 같은 TCN     vs     MobileNet 특징 + 같은 TCN',36,'#A8E8DB',True)
text(126,1823,'같은 1fps · 32편 · 원본그룹 4fold · seed 2개 · 400 업데이트 · 같은 후보 예산',29,'#DFE7F5')
text(126,1872,'이 실험만으로 KTS 대비 TCN의 우열을 분리할 수 없음: 특징·검출기·평가 조건을 함께 맞춰야 함',29,'#DFE7F5')
text(126,1920,'입력 차원·첫 projection 크기·원 인코더 전처리는 다름. 32편은 개발 노출 자료이며 독립 최종 평가가 아님.',27,'#B8C7DF')
text(95,2016,'도식은 개념 설명용이며, 실제 점수·경계 위치·유사도 측정값을 나타내지 않습니다.',28,MUTED)
text(95,2066,'근거: Task109 README / config / run.py · unified s1bench/methods.py · Potapov et al. (2014) · Bai et al. (2018)',24,MUTED)
text(95,2110,'2026-10-21  |  S15P31E109-112  |  Pretendard  |  로컬 문서 · 실험/라벨 원본 수정 없음',24,MUTED)
svg.append('</svg>')
(HERE/'tcn_vs_kts_pipeline.svg').write_text('\n'.join(svg),encoding='utf-8')
im.save(HERE/'tcn_vs_kts_pipeline.png',optimize=True)
im.resize((1200,1090),Image.Resampling.LANCZOS).save(HERE/'preview.png')
for name in ['Regular','Bold']:
    (HERE/'fonts').mkdir(exist_ok=True)
    if FONTS.resolve() != (HERE/'fonts').resolve():
        shutil.copy2(FONTS/f'Pretendard-{name}.ttf',HERE/'fonts'/f'Pretendard-{name}.ttf')
        shutil.copy2(FONTS/f'Pretendard-{name}.woff2',HERE/'fonts'/f'Pretendard-{name}.woff2')
print(HERE/'tcn_vs_kts_pipeline.png')
