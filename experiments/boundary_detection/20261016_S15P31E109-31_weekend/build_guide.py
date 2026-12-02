"""Build a Korean, vector-first illustrated guide with measured run snapshot."""
from pathlib import Path
import json,math,csv,collections
from xml.sax.saxutils import escape
import numpy as np
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.colors import HexColor,Color,white
from reportlab.platypus import Paragraph
from reportlab.lib.styles import ParagraphStyle
import run

HERE=Path(__file__).resolve().parent;DATA=HERE/'runs/20261016_initial'
OUT=HERE/'output/pdf/s1_benchmark_illustrated_guide.pdf'
W,H=960,680
INK='#152D46';MUTED='#536A80';BLUE='#2464D8';TEAL='#087D84';BG='#F2F6FB';ORANGE='#B9691B'
pdfmetrics.registerFont(TTFont('Ko','C:/Windows/Fonts/malgun.ttf'))
pdfmetrics.registerFont(TTFont('KoB','C:/Windows/Fonts/malgunbd.ttf'))

METHODS=[
dict(title='균일 샘플링',ids=['uniform'],flow=['전체 시간축','고른 간격 배치','B장 관측'],idea='영상을 일정하게 훑는 가장 단순한 기준선이다. 변화 점수를 계산하지 않아도 얻을 수 있는 관측 수준을 알려준다.',example='4분 영상에 120장이라면 평균 2초에 한 장이다. 이번 구현은 공통 10초 안전망을 먼저 놓고, 남은 예산을 가장 큰 빈 간격에 채운다.',compare='같은 영상에서 B를 60·120·240장처럼 바꾸고, 적응형 방법과 최종 프레임 수를 정확히 맞춘다.',metric='경계 전후 관측률과 5초 이하 투입 라벨 구간 포착률. 다른 방법이 이 기준보다 나은지가 첫 판단이다.',limit='단순한 정답이 아니다. 짧은 사건이 샘플 사이에 있으면 빠지고, 장면의 중요도에 따라 예산을 재배치하지 못한다.',terms='기준선(baseline): 새 방법의 효과를 판단하기 위한 비교 기준. B: 모델에 보여줄 최종 프레임 수.'),
dict(title='방법론 1 - 인접 프레임 차분',ids=['gray_adjacent'],flow=['직전 프레임','픽셀 밝기 차이','변화 상위 후보'],idea='바로 앞 이미지와 지금 이미지의 밝기 차이를 계산한다. 손이나 국자가 크게 움직이면 점수가 커진다.',example='팬을 계속 젓는 동안 화면은 많이 바뀐다. 반대로 흰 우유를 흰 밥에 조금 넣으면 사건은 중요해도 밝기 차이는 작을 수 있다.',compare='흑백 인접 차분과 HSV 인접 비교를 분리하고, 같은 B에서 앞뒤 구간 비교와 대조한다. 원래 팀 코드 전체를 재현했다고 주장하지 않는다.',metric='경계 후보 재현율, 실제 전후 관측률. 움직임만 큰 구간으로 후보가 몰리는지는 선택 타임라인에서 확인한다.',limit='차분은 움직임의 크기에 가깝다. 큰 점수가 재료 투입이나 레시피 단계 전환을 뜻하지 않는다.',terms='차분: 두 수치의 차이. 상위 K: 점수가 높은 후보 K개. NMS: 가까운 중복 후보를 억제하는 규칙.'),
dict(title='방법론 2 - 임베딩 군집 경계',ids=['dino_kmeans'],flow=['DINOv2 특징','K-means 군집','군집이 바뀐 시점'],idea='이미지를 숫자 벡터로 바꾼 뒤 비슷한 모습끼리 묶는다. 시간 순서에서 묶음 번호가 달라지는 시점을 경계 후보로 삼는다.',example='빈 팬·재료가 들어간 팬·익은 팬이 다른 묶음에 들어갈 수 있다. 같은 젓기 동작도 손의 위치 때문에 다른 묶음으로 갈 수 있다.',compare='DINOv2-base patch 평균 특징을 사용한다. 군집 수는 영상 길이/30초의 올림, seed=0, n_init=10으로 사전 고정한다.',metric='같은 K의 경계 재현율과 같은 B의 전후 관측률. 임베딩 추출 시간도 별도 계산한다.',limit='군집은 의미 라벨이 아니다. 같은 상태가 여러 군집으로 나뉘거나, 짧은 투입이 큰 군집에 흡수될 수 있다.',terms='임베딩: 이미지의 정보를 담은 숫자 배열. 군집: 비슷한 배열의 묶음. K-means의 K와 후보 수 K는 별개의 수다.'),
dict(title='방법론 3 - 차분과 군집 반반',ids=['half_gray_dino'],flow=['차분 후보 + 군집 후보','순위를 번갈아 합침','중복 제거 + 공통 관측'],idea='움직임 신호와 모습 변화 신호가 서로 놓친 사건을 보완하는지 확인한다. 한쪽이 좋아도 예산을 반으로 나누면 그 이점이 줄 수 있다.',example='차분이 기름 붓기를 찾고 군집이 재료가 쌓인 상태를 찾으면 보완된다. 둘 다 같은 젓기만 찾으면 중복 비용만 생긴다.',compare='차분 단독·군집 단독·번갈아 합친 방법을 같은 B에서 비교한다. 이 구현은 후보 순위를 교차하며, 중복 후보는 한 번만 사용한다.',metric='단독보다 추가 포착한 경계 수, 영상별 개선/악화, 실제 선택 프레임 예산.',limit='반반 결합과 점수 평균 결합은 같은 방법이 아니다. 이번 조건을 팀 원본 구현과 동일하다고 간주하지 않는다.',terms='결합(fusion): 두 신호를 합치는 것. 중복 제거: 같은 시간의 입력을 여러 번 세지 않는 처리.'),
dict(title='HSV와 ROI - 어디를 볼 것인가',ids=['hsv_full','hsv_center_proxy'],flow=['전체 / 중앙 타원','색 분포 비교','동일 후보 선택'],idea='HSV는 색상·채도·밝기의 분포를 비교한다. ROI는 비교할 화면 영역이다. 팬 주변의 손이나 배경을 줄이면 중요한 변화가 남는지 본다.',example='전체 화면에 손이 들어오면 큰 변화가 생긴다. 팬 내부만 보면 배경 변화는 줄지만, 팬 밖의 재료 투입 준비 장면도 잃을 수 있다.',compare='전체 HS/V와 고정 중앙 타원 HS/V를 비교한다. 타원 중심=(0.5,0.55), 반축=(0.32,0.35). 영상별 팬 위치를 보고 조정하지 않는다.',metric='전후 관측률과 사건 유형별 포착률. 실제 팬 IoU와 추적 실패는 이번 실행에서 측정하지 않았다.',limit='중앙 타원은 팬 위치의 대리 영역(proxy)이다. 수동 팬 ROI·자동 팬 검출·추적 ROI의 성능으로 해석할 수 없다.',terms='H: 색상, S: 채도, V: 밝기. 히스토그램: 값이 얼마나 분포하는지 세는 표. ROI: 관심 영역.'),
dict(title='앞뒤 구간 비교 - HSV / Lab',ids=['lab_tw5','lab_center_tw5','hsv_tw5'],flow=['직전 5초 + 직후 5초','평균 특징 비교','상태 변화 후보'],idea='한 장씩 비교하지 않고 전후의 여러 프레임을 평균 낸다. 양쪽에 반복되는 손동작보다 투입 후 남는 차이에 반응하는지 확인한다.',example='계속 젓는 모습은 양쪽 평균에 비슷하게 섞인다. 고추장을 넣어 전체 색이 바뀌면 전후 평균 차이가 커질 수 있다.',compare='전체 Lab, 중앙 타원 Lab, 전체 HSV를 구분한다. 기본 창은 5초로 고정하고, 후보 선택·B는 통일한다.',metric='경계 전후 관측률, ±1/2초 재현율. 연속 투입이 한 봉우리로 합쳐지는지는 실제 점수 곡선으로 확인한다.',limit='5초 창 안에 사건이 여러 개면 위치가 흐려진다. 경계 양옆의 데이터를 사용하므로 오프라인 방법이며 실시간 성능은 검증하지 않는다.',terms='시간창(window): 비교에 쓰는 시간 범위. Lab: 밝기와 두 색 축의 색 공간. 거리: 특징이 얼마나 다른지 나타내는 수.'),
dict(title='앞뒤 구간 비교 - CLIP / DINOv2',ids=['clip_tw5','dino_tw5'],flow=['전후 이미지 특징','평균 임베딩 거리','경계 후보'],idea='색 분포 대신 학습된 시각 특징을 비교한다. 색이 비슷해도 모양이나 장면 구성이 달라진 것을 볼 수 있는지 실험한다.',example='우유·치즈·밥처럼 모두 밝은 재료는 색 특징만으로 구분하기 어렵다. 임베딩이 이를 보완하는지는 실제 데이터로 판단해야 한다.',compare='CLIP ViT-B-16 LAION2B와 DINOv2-base를 새로 추출한다. 같은 2fps 격자·5초 창·최종 B를 사용한다. 이번 벤치 한정 사용자 승인을 기록했다.',metric='같은 영상·같은 B의 포착률. CPU 추출 시간과 사용한 모델/가중치 식별을 함께 본다.',limit='임베딩은 사건 정답을 보장하지 않는다. 공식 전처리의 중심 자르기 때문에 화면 가장자리의 투입 단서가 잘릴 수 있다.',terms='CLIP·DINOv2: 이미지 특징을 만드는 사전학습 모델. 코사인 거리: 두 벡터의 방향 차이. 특징 추출은 생성형 판독과 별개.'),
dict(title='PELT - 구간 전체를 나누기',ids=['pelt_lab_fixed_grid'],flow=['Lab 특징 시계열','구간 분할 + 벌점','변화점 후보'],idea='각 구간 안의 특징은 비슷하고 구간끼리는 달라지도록 시간축을 나눈다. 너무 많이 나누는 것을 벌점으로 억제한다.',example='같은 재료를 볶는 긴 구간과 다른 재료가 들어간 다음 구간을 따로 묶는다. 벌점을 높이면 대체로 더 적은 변화점이 나온다.',compare='1fps Lab 특징에 RBF PELT를 적용한다. 사전 고정한 벌점 2·5·10·20의 변화점 합집합을 Lab 국소 점수로 정렬한다.',metric='후보 K와 실제 K를 함께 보고, 동일 B에서 전후 관측률을 비교한다. 고정 벌점별 변화점 수도 보존한다.',limit='이번 구현은 단일 벌점 PELT가 아닌 명시적 후보 합집합 변형이다. 정답 경계 개수를 벌점 설정에 사용하지 않았다.',terms='변화점(change point): 특징의 성질이 달라지는 시점. 벌점(penalty): 분할을 늘릴 때 부과하는 비용. RBF: 특징 유사도를 재는 커널.'),
dict(title='다중 특징 - 무엇이 기여했는가',ids=['feature_color','feature_texture','feature_shape','feature_motion','feature_fusion'],flow=['색 / 질감 / 형상 / 움직임','각각 점수 계산','순위 평균 결합'],idea='단일 특징이 놓치는 사건을 다른 특징이 보완하는지 확인한다. 좋은 특징과 나쁜 특징을 합치면 오히려 성능이 낮아질 수 있다.',example='색은 양념 변화를, 질감은 표면 변화를 볼 수 있다. 하지만 국자 움직임이 에지와 질감을 동시에 바꾸면 중요하지 않은 신호가 강화될 수 있다.',compare='PMSC 코드의 색·질감·형상·움직임 네 블록을 각각 비교한 뒤 순위 평균을 낸다. 과거 팀원 제안의 특징 5종과 동일한 재현이라고 주장하지 않는다.',metric='각 특징 단독 대비 결합의 전후 관측률 변화, 사건 유형별 차이. 추가 특징의 계산 부담.',limit='에지 연결 성분 수는 실제 재료 개수가 아니다. 같은 크기의 순위 점수가 같은 사건 확률을 의미하지도 않는다.',terms='LBP: 주변 밝기 패턴을 요약하는 질감 특징. 엔트로피: 분포의 퍼진 정도. 에지: 밝기가 급히 바뀌는 선. 소거 실험: 일부를 빼고 효과 확인.'),
dict(title='진입 × 지속 변화 - 투입의 흔적',ids=['entry_proxy','entry_x_persistence'],flow=['중앙 영역 움직임','남는 상태 차이','두 점수 곱'],idea='무언가 들어오는 움직임과 그 뒤의 상태 변화가 함께 있을 때 후보 점수를 높인다. 손이 들어왔다 나간 것만으로 투입이라고 판단하지 않는다.',example='손이 국자를 넣고 젓기만 한 경우와, 재료를 붓고 팬 색이 바뀐 경우가 어떻게 다른지 비교한다.',compare='진입 대리 신호(중앙 움직임 최대) 단독과, 다중 특징의 전후 변화 점수를 곱한 조건을 같은 B에서 비교한다.',metric='투입 라벨 구간 포착률, 비투입 경계 관측률. 손만 출입하는 음성 사례의 독립 정답은 아직 없으므로 오탐률을 확정하지 않는다.',limit='객체 검출이나 손 추적을 실행한 것이 아니다. 이번 진입 신호는 움직임 근사이며, 곱하면 둘 중 하나가 약한 사건도 사라질 수 있다.',terms='지속성: 변화가 한순간에 그치지 않는 성질. 대리 신호(proxy): 직접 측정하기 어려운 대상을 대신하는 수치.'),
dict(title='PMSC - 영속 상태 변화',ids=['pmsc_full_w5','pmsc_color_w5','pmsc_full_no_persistence','pmsc_full_w3','pmsc_full_w8'],flow=['다변량 상태 벡터','전후 평균·분산 비교','시간 평활 결합'],idea='색·질감·형상·움직임을 함께 표현하고, 전후 분포의 평균과 퍼짐이 얼마나 달라지는지 계산한다. 이웃 시간의 점수도 섞어 순간 잡음을 줄인다.',example='한 프레임이 손에 가려진 변화보다, 재료가 들어온 뒤 여러 프레임에 남는 색·질감 변화에 반응하는지 본다.',compare='전체 특징/색만, 지속성 결합 있음/없음, 창 3/5/8초를 분리한다. 기본 비교는 전체 화면으로 고정한다.',metric='전후 관측률과 투입·다른 전환별 결과. 창을 넓혔을 때 짧은 사건 누락이 늘어나는지도 본다.',limit='현재 지속성은 점수의 2초 이동평균을 30% 섞는 구현이다. 사건이 물리적으로 지속된다고 증명하는 검사가 아니다.',terms='다변량: 여러 특징을 함께 쓰는 것. 평균 이동: 중심 값 변화. 분산 이동: 퍼짐 변화. MAD: 이상치 영향을 줄이는 크기 기준.'),
dict(title='Foote - 자기유사도와 새 구간',ids=['foote_style_lab','foote_style_dino'],flow=['시간별 정규화 특징','전후 유사도 대비','새로움 점수'],idea='앞 구간 내부와 뒤 구간 내부는 비슷하지만, 앞과 뒤가 서로 다르면 경계 점수를 높인다. 시간 구조를 활용하는 또 다른 비교다.',example='같은 재료를 볶는 상태 A가 이어지다가 재료가 추가된 B로 바뀌면 전후 특징 덩어리의 차이가 커진다.',compare='정규화 특징에 직전/직후 5초 평균 차이의 제곱을 사용한다. Lab와 DINO 특징은 별도 조건이다.',metric='동일 K의 경계 재현율, 동일 B의 관측률. 특히 가까이 연속되는 사건이 합쳐지는지 확인한다.',limit='명시적 자기유사도 행렬 전체를 저장하지 않는 checkerboard novelty의 간소화 형태다. 원 논문 전체 파이프라인 재현은 아니다.',terms='자기유사도: 영상 속 서로 다른 시점끼리의 유사도. novelty: 기존 구간과 얼마나 달라졌는지 나타내는 새로움 점수.'),
dict(title='ABD 스타일 - 평활화 후 인접 비교',ids=['abd_style_lab','abd_style_dino'],flow=['특징 시계열 평균','이웃 특징 거리','국소 경계 후보'],idea='프레임 특징을 시간축으로 먼저 부드럽게 만든 뒤 이웃 시점의 차이를 비교한다. 잡음을 줄이는 이점과 짧은 사건을 지우는 손실을 본다.',example='여러 번 흔들리는 손은 평균 내면 약해질 수 있다. 1초 동안만 보이는 투입도 평균에 묻힐 수 있다.',compare='Lab와 DINO 특징에 5초 이동평균을 적용하고 인접 코사인 차이를 계산한다. 같은 4초 후보 간격·관측 규칙을 사용한다.',metric='5초 이하 투입 라벨 구간 포착률과 경계 전후 관측률. 후보 재현율만 좋아지고 실제 관측은 악화하는지도 확인한다.',limit='논문의 모든 구간 정리·추론 단계를 재현한 것이 아니다. 이번 이름은 ABD-inspired smoothing 변형을 의미한다.',terms='평활화(smoothing): 주변 값들을 평균 내서 출렁임을 줄이는 처리. 시간 해상도: 서로 가까운 사건을 구별하는 능력.'),
dict(title='자동 팬 검출·추적 - 별도 확장 실험',ids=[],flow=['팬 자동 검출','팬 위치 추적','팬 안 변화 비교'],idea='ROI를 사람이 지정하는 작업을 자동화하는 문제다. 경계 점수 함수의 개선과 팬 위치 정확도 개선은 분리해서 평가해야 한다.',example='팬을 정확히 따라가도 투입 순간을 놓칠 수 있고, 위치가 조금 틀려도 전체 색 변화는 잡을 수 있다.',compare='필요한 추가 실험: 동일 HSV/선택기에서 수동 초기화와 자동 초기화를 대조하고, 수동 팬 마스크 표본으로 IoU와 추적 실패를 측정한다.',metric='팬 IoU, 추적 실패 비율, 초기화 작업 시간, 동일 B의 사건 관측률을 각각 보고한다.',limit='이번 실행에는 자동 팬 검출기·추적용 정답이 없다. 중앙 타원 결과를 이 실험의 결과로 대체하지 않는다.',terms='IoU: 두 영역의 겹치는 넓이 / 합친 넓이. 검출: 현재 위치 찾기. 추적: 시간에 따라 같은 대상을 연결하기.'),
]

METHODS[1]['ids'].append('dino_adjacent')
METHODS[1]['compare'] += ' DINO 인접 코사인 거리도 별도 특징 변형으로 기록한다.'
METHODS[4]['ids'] += ['hs_rank_reference','hs_v_rank_reference']
METHODS[4]['compare'] = '전체/중앙 타원 HS·V 거리 평균을 대조한다. 기존 feature_scores의 HS 단독과 HS+V 백분위 평균도 별도 고정 참조로 추가했다. 공통 캐시·선택기를 쓰므로 기존 전체 파이프라인의 동일 재현은 아니다.'
METHODS[3]['limit'] += ' 결합 후 전역 NMS는 추가하지 않는다.'
METHODS[7]['compare'] += ' 최소 구간은 2초이며 합집합 뒤 추가 NMS는 없다.'

class Guide:
    def __init__(self):
        OUT.parent.mkdir(parents=True,exist_ok=True);self.c=canvas.Canvas(str(OUT),pagesize=(W,H));self.n=0
        self.c.setTitle('S1 벤치마크 시각 해설과 실제 실행 기록');self.c.setAuthor('Robotable / S15P31E109-31')
    def txt(self,x,y,s,size=14,color=INK,b=False):
        self.c.setFont('KoB' if b else 'Ko',size);self.c.setFillColor(HexColor(color));self.c.drawString(x,H-y-size,s)
    def para(self,x,y,s,width=400,size=14,color=INK):
        sty=ParagraphStyle('p',fontName='Ko',fontSize=size,leading=size*1.55,textColor=HexColor(color),wordWrap='CJK')
        p=Paragraph(escape(s).replace('\n','<br/>'),sty);ww,hh=p.wrap(width,H);assert y+hh<H-44,(self.n,s[:30],y,hh);p.drawOn(self.c,x,H-y-hh);return y+hh
    def rect(self,x,y,w,h,fill='#FFFFFF',stroke=None):
        self.c.setFillColor(HexColor(fill));self.c.setStrokeColor(HexColor(stroke or fill));self.c.roundRect(x,H-y-h,w,h,12,fill=1,stroke=bool(stroke))
    def line(self,x,y,x2,y2,color=BLUE,width=2):
        self.c.setStrokeColor(HexColor(color));self.c.setLineWidth(width);self.c.line(x,H-y,x2,H-y2)
    def arrow(self,x,y,x2,y2):
        self.line(x,y,x2,y2);a=math.atan2(y2-y,x2-x);p=self.c.beginPath();p.moveTo(x2,H-y2)
        for ang in [a-.5,a+.5]:p.lineTo(x2-9*math.cos(ang),H-(y2-9*math.sin(ang)))
        p.close();self.c.setFillColor(HexColor(BLUE));self.c.drawPath(p,fill=1,stroke=0)
    def page(self,title,sub=''):
        if self.n:self.c.showPage()
        self.n+=1;self.c.setFillColor(HexColor(BG));self.c.rect(0,0,W,H,fill=1,stroke=0)
        self.c.bookmarkPage(f'page_{self.n}');self.c.addOutlineEntry(title,f'page_{self.n}',level=0,closed=False)
        self.txt(38,22,'ROBOTABLE / S1 BENCHMARK FIELD GUIDE',11,TEAL,True)
        self.txt(38,55,title,29,INK,True)
        if sub:self.para(40,102,sub,880,12,MUTED)
        self.line(38,637,922,637,'#CEDBE8',1)
        self.txt(38,646,'2026.10.16  |  S15P31E109-31  |  개념 도식과 실제 측정은 구분하여 표시',10,MUTED)
        self.txt(877,646,f'{self.n:02d}',11,MUTED,True)
    def flow(self,labels,y=160):
        count=len(labels);ww=(860-(count-1)*38)/count
        for i,l in enumerate(labels):
            x=50+i*(ww+38);self.rect(x,y,ww,66,'#E1EBFC');self.para(x+14,y+19,l,ww-28,15,BLUE)
            if i<count-1:self.arrow(x+ww+6,y+33,x+ww+32,y+33)
    def callout(self,y,title,s,color=TEAL):
        self.rect(38,y,884,85,'#E2F0F0' if color==TEAL else '#E5EDFC');self.txt(55,y+12,title,14,color,True);self.para(55,y+38,s,850,12)
    def method(self,m,completed):
        status='13편 실행 완료' if m['ids'] and all(completed.get(k,0)>=13 for k in m['ids']) else ('일부 영상 실행 / 나머지 진행 중' if any(k in completed for k in m['ids']) else '후속 확장 / 미실행')
        self.page(m['title'],f'이 페이지가 답하는 질문: 어떤 신호를 쓰며, 무엇과 비교해야 효과를 판단할 수 있는가?  |  {status}')
        self.flow(m['flow'],151)
        y=245
        for title,key in [('무엇을 하는가','idea'),('조리 영상으로 이해하기','example'),('이번에 어떻게 비교하는가','compare')]:
            self.txt(46,y,title,16,BLUE,True);y=self.para(46,y+31,m[key],420,14)+24
        y=245
        for title,key in [('볼 지표','metric'),('이 결과의 한계','limit'),('용어 풀이','terms')]:
            self.txt(510,y,title,16,TEAL,True);y=self.para(510,y+31,m[key],403,14)+24
        ids=', '.join(m['ids']) if m['ids'] else '자동 팬 탐지·추적: 별도 데이터/실행기 필요'
        self.para(46,599,'결과 조건 ID: '+ids,865,10,MUTED)

def load_results():
    protocol=json.loads((DATA/'protocol.json').read_text(encoding='utf-8'))
    paths=[DATA/'results.json',DATA/'reference_baselines/results.json',DATA/'embedding/results.json'];rows=[];cand=[]
    for p in paths:
        if p.exists():
            data=json.loads(p.read_text(encoding='utf-8'));rows+=data['rows'];cand+=data['candidate_rows']
    return protocol,rows,cand
def stats(rows,split,rate):
    groups=collections.defaultdict(list)
    for r in rows:
        if r['split']==split and r['frames_per_second_budget']==rate:groups[r['method']].append(r)
    return sorted([dict(method=k,n=len(v),hits=sum(r['boundary_observed'] for r in v),refs=sum(r['n_boundaries'] for r in v),score=sum(r['boundary_observed'] for r in v)/max(1,sum(r['n_boundaries'] for r in v)),macro=np.mean([r['boundary_observation_recall'] for r in v])) for k,v in groups.items()],key=lambda a:-a['score'])
def main():
    protocol,rows,cand=load_results();g=Guide();done={m:len({r['video_id'] for r in rows if r['method']==m}) for m in set(r['method'] for r in rows)};items=protocol['inputs'];evals=[v for v in items if v['split']=='evaluation']
    g.page('S1 벤치마크를 돌리면서 이해하기','각 벤치의 원리·용어·비교 조건·해석 방법과 현재 실행 결과를 연결한 안내서')
    g.rect(40,160,880,195,'#DDE9FC');g.txt(64,182,'중요한 조리 사건을 더 적은 관측으로 보여주는가?',29,BLUE,True)
    g.para(65,240,'S1은 영상을 보고 중요한 시점의 후보를 고른다. 후보 주변을 자세히 관측하면, 후속 S2가 재료 투입과 상태 변화를 읽을 기회가 생긴다. 이 벤치는 그 기회와 필요한 입력량을 비교한다.',820,18)
    g.flow(['S1 후보 생성','공통 프레임 선택','관측 평가 → S2 확인'],390)
    g.para(60,490,f'이번 입력: {len(items)}편 / 개발 2편·평가 {len(evals)}편 / 참조 경계 {sum(len(v["boundaries"]) for v in items)}개\n데이터 출처: 직접 사람 라벨 + 사람이 검수한 AI 라벨. 같은 조건의 결과끼리 비교한다.\n읽는 순서: 공통 규칙 → 방법별 해설 → 용어 사전 → 실제 결과와 한계.',840,15)

    g.page('이 PDF의 실행 상태','완료된 조건과 진행 중인 조건을 구분한 스냅샷이다. 수치는 다음 갱신 때 바뀔 수 있다.')
    from datetime import datetime,timezone,timedelta
    stamp=datetime.now(timezone(timedelta(hours=9))).strftime('%Y-%m-%d %H:%M:%S KST')
    g.txt(48,158,'문서 갱신: '+stamp,17,TEAL,True)
    ep=DATA/'embedding/results.json';emb=json.loads(ep.read_text(encoding='utf-8')) if ep.exists() else {'rows':[],'status':'not_started'}
    ecount=len({r['video_id'] for r in emb['rows']});s2file=DATA/'s2/summary.json';receipts=list((DATA/'s2/calls').rglob('receipt.json'))
    classic=json.loads((DATA/'results.json').read_text(encoding='utf-8'))['rows'];refpath=DATA/'reference_baselines/results.json'
    if refpath.exists():classic+=json.loads(refpath.read_text(encoding='utf-8'))['rows']
    blocks=[('비모델 관측 비교',f"13/13편 · {len(set(r['method'] for r in classic))}조건 · {len(classic)}개 관측 조건 완료. 기존 점수 정의 2종은 사후 고정 참조 추가이며 S2 후보 풀은 바꾸지 않았다."),('CLIP / DINOv2 비교',f"{ecount}/13편 · 7개 임베딩 조건. 상태: {emb['status']}. 완료된 같은 영상끼리만 비교하며 미완료 수치를 채워 넣지 않는다."),('Gemini S2 탐색 확인',f"초기 배치 영수증 {len(receipts)}개 저장. "+('3편 초기 비교 완료. 전체 주 후보 선정 후 임베딩 대상은 별도 추가 확인.' if s2file.exists() else '3편 비교 진행 중. API 사전 검증 1회는 별도 기록.')),('판단 범위','초기 결과는 특정 데이터와 관측 규칙의 비교다. 자동 팬 추적·실제 짧은 투입 독립 정답·사람 간 경계 차이는 이번 범위에서 미측정이다.')]
    finalphase=DATA/'s2_finalists/summary.json'
    if finalphase.exists():
        ex=json.loads(finalphase.read_text(encoding='utf-8'));base_s2=json.loads(s2file.read_text(encoding='utf-8'))
        blocks[2]=('Gemini S2 비교 완료',f"3편·5개 관측 방식. 초기 {base_s2['calls']}회 + 추가 {ex['calls']}회 실제 요청. 기존 균일 응답은 재사용했고 API 사전 점검 1회는 별도 기록했다.")
    y=225
    for a,b in blocks:g.txt(48,y,a,16,BLUE,True);y=g.para(48,y+29,b,860,15)+22

    g.page('먼저 읽을 결과 - 무엇을 결정할 수 있나','수치의 범위와 의미를 함께 읽는다. 상세 방법·용어·실행 증거는 뒤쪽 페이지와 PDF 책갈피에서 찾을 수 있다.')
    eligible=[r for r in stats(rows,'evaluation',.5) if r['n']==len(evals)]
    leaders=' / '.join(f"{r['method']} {r['score']:.1%}" for r in eligible[:3])
    g.txt(48,155,'1  같은 예산의 정밀 관측 기회',20,BLUE,True)
    g.para(48,193,'평가 11편, 중간 예산에서 현재 완료된 상위 조건: '+leaders+'. 이는 경계 양쪽을 1초 이내로 보는 비율이며 사건을 올바르게 인식한 비율이 아니다.',860,16)
    g.txt(48,295,'2  S2 복원 품질은 별도 확인',20,TEAL,True)
    if (DATA/'s2_finalists/summary.json').exists():
        originals=json.loads((DATA/'s2/summary.json').read_text(encoding='utf-8'))['results'];extensions=json.loads((DATA/'s2_finalists/summary.json').read_text(encoding='utf-8'))['results'];srows=originals+extensions
        comparisons=[r for r in srows if r['method']!='uniform'];wins=sum(r['macro_iou']>next(u['macro_iou'] for u in originals if u['method']=='uniform' and u['video_id']==r['video_id']) for r in comparisons)
        s=f'거친 행동 범주 탐색에서 적응형 방식이 균일의 영상별 mIoU를 넘은 경우는 {wins}/{len(comparisons)}개 비교였다. 3편·1회·단순 범주 유지 복원이라는 한계를 가진 결과다.'
    else:s='초기 S2 탐색에서는 균일이 PMSC·Lab보다 세 영상 모두 mIoU가 높았다. 개발에서 고른 DINO·CLIP의 추가 S2 확인이 진행 중이다.'
    g.para(48,333,s,860,16)
    g.txt(48,435,'3  다음 결정의 기준',20,BLUE,True)
    g.para(48,473,'S1 관측률과 S2의 시간 복원 품질을 함께 보고 채택한다. 선택 방법·전체 구간 안전망의 밀도·사건의 지속 시간을 복원하는 규칙을 분리해서 확인해야 한다. 자동 팬 추적은 별도 정답과 구현이 필요한 확장 과제로 남는다.',860,16)
    g.para(48,594,'비교 기준을 유리하게 바꾸거나 실패 출력을 빼지 않았다. 고정 입력·개발/평가 구분·실제 사용량·재시도·검산 결과를 함께 보존한다.',860,11,MUTED)

    g.page('이번 실행의 범위와 증거 수준','사람 라벨, AI 초안, 원 논문 재현 여부를 구분한다.')
    blocks=[('사용한 정답','JSON에 human_reviewed·completed·모든 구간 reviewed가 있고, CSV와 시간 구간이 일치하는 human / human_reviewed_ai 자료. 이번 작업에서 새 사람 검수나 합의 정답을 만들지는 않았다.'),('제외한 자료',f'레시피 압축 초안 또는 검수 미완료 {len(protocol["excluded"])}건을 주 비교에서 제외했다. 긴 레시피 구간만으로 1초짜리 투입의 실제 시작·끝을 보장할 수 없기 때문이다.'),('구현의 범위','중앙 타원은 팬 검출 결과가 아니다. 팀 방법론은 명시한 재구현 조건이며, ABD/Foote/PELT 변형은 원 논문 전체의 성능 재현이 아니다.'),('새 모델 사용','사용자가 이번 벤치의 CLIP·DINOv2 신규 특징 추출을 명시적으로 허용했다. 생성형 판독은 .env의 Gemini 3.8 Flash / medium만 사용하며 키는 기록하지 않는다.')]
    y=155
    for a,b in blocks:g.txt(48,y,a,17,BLUE,True);y=g.para(48,y+32,b,860,15)+29

    g.page('공정한 예산 - K와 B는 다르다','K는 경계 후보 수, B는 실제로 관측할 중복 없는 프레임 수다.')
    g.flow(['후보 K개','주변 ±2초 확장','중복 제거 → B장'],155)
    g.para(48,250,'후보가 같은 구간에 몰리면 확장한 프레임들이 겹친다. 따라서 K가 같아도 S2 입력량은 다르다. 본 비교에서는 10초 안전망을 공통으로 유지하고 최종 B를 정확히 맞춘다.',860,17)
    for i,(name,rate) in enumerate([('낮은 예산',.25),('중간 예산',.5),('높은 예산',1)]):
        x=48+i*300;g.rect(x,355,275,148);g.txt(x+18,371,name,18,TEAL,True);g.txt(x+18,411,f'{rate:g}장/초 상당',22,BLUE,True);g.txt(x+18,451,f'4분 영상 → {math.ceil(240*rate)}장',14)
    g.callout(530,'고정한 비교 규칙','2fps 격자, ±2초 주변 관측, 10초 안전망. 점수 기반 후보는 4초 NMS, PELT·반반 결합은 고유 선택 규칙을 쓴다. 최종 B는 동일하게 맞춘다.')

    g.page('지표 읽기 - 경계를 찾는 것과 보는 것','아래 숫자와 시간축은 용어를 설명하는 가상 예시이며 실험 결과가 아니다.')
    g.flow(['정답 경계 10개','후보 중 6개 일대일 매칭','Recall = 6 / 10'],150)
    g.para(48,250,'재현율(Recall)은 정답 중 찾은 비율이다. 정밀도(Precision)는 낸 후보 중 맞은 비율이다. F1은 두 비율의 조화평균이다. 후보를 많이 내면 재현율만 쉽게 높아질 수 있다.',860,16)
    g.para(48,340,'±2초 매칭은 후보와 정답 시간이 2초 이내라는 뜻이다. 이번 매칭은 하나의 후보가 두 정답을 맞히지 못하게 하며, 가능한 매칭 개수를 먼저 최대화한다.',860,16)
    g.line(90,460,870,460,MUTED);g.line(480,420,480,490,ORANGE,3);g.txt(435,492,'정답 경계',12,ORANGE)
    for x,label in [(430,'직전 프레임'),(520,'직후 프레임')]:g.c.setFillColor(HexColor(BLUE));g.c.circle(x,H-460,5,fill=1,stroke=0);g.txt(x-48,430,label,12,BLUE)
    g.callout(535,'주 지표: 경계 전후 관측률','경계 직전과 직후의 선택 프레임 간격이 1초 이하이면 관측 성공. 후보 근처에 한 장만 있는 것은 성공으로 세지 않는다.')

    g.page('투입 구간 포착률의 정확한 의미','관측이 가능했다는 것은 모델이 사건을 올바르게 이해했다는 뜻이 아니다.')
    g.flow(['투입으로 이름 붙은 구간','구간 안 선택 프레임 존재','포착 / 미포착 집계'],155)
    g.para(48,255,'현재 영어 라벨이 Add / Adding / Pour / Pouring으로 시작하는 구간 등을 규칙으로 묶는다. 구간은 [start, end)로 처리하므로 정확히 end에 있는 프레임은 그 구간에 포함하지 않는다.',860,16)
    g.para(48,350,'길이가 5초 이하인 투입 라벨 구간은 별도로 집계한다. 이것은 짧은 사건의 대리 지표다. 사람이 실제 재료가 떨어지는 모든 순간을 독립적으로 주석한 정답과는 다르다.',860,16)
    g.callout(510,'숫자를 과대 해석하지 않기','긴 투입 단계 안의 프레임 1장이 실제 붓는 순간을 담는다고 보장할 수 없다. 짧은 실제 투입 정답은 추가 주석이 필요하다.')

    g.page('개념 확대 - 군집은 행동 이름이 아니다','원리 설명을 위한 가상 도식. 아래 점과 군집 번호는 실제 벤치 결과가 아니다.')
    rng=np.random.default_rng(3);palette=['#2464D8','#087D84','#BA7434'];centers=[(155,245),(340,310),(205,440)]
    g.rect(45,158,420,355)
    for j,(cx,cy) in enumerate(centers):
        for dx,dy in rng.normal(0,22,(22,2)):
            g.c.setFillColor(HexColor(palette[j]));g.c.circle(cx+dx,H-(cy+dy),3,fill=1,stroke=0)
        g.txt(cx+27,cy-42,chr(65+j),17,palette[j],True)
    g.txt(66,175,'한 점 = 한 프레임의 특징',16,BLUE,True)
    g.para(500,170,'왼쪽은 이미지 특징을 2차원으로 비유한 그림이다. 비슷한 점들을 묶으면 A·B·C 같은 군집 번호가 생긴다. 번호 자체에는 볶기·투입 같은 의미가 없다.',400,17)
    labels=['A','A','B','A','C','C'];xx=505
    for i,l in enumerate(labels):
        g.rect(xx+i*66,340,52,53,palette[ord(l)-65]);g.txt(xx+17+i*66,351,l,19,'#FFFFFF',True)
    g.txt(505,410,'실제 시간 순서: A → B → A → C',17,TEAL,True)
    g.para(505,453,'같은 군집으로 다시 돌아올 수도 있다. 시간에서 번호가 바뀐 지점이 중요한 전환인지 정답 경계와 비교한다.',400,15)
    g.callout(540,'벤치가 확인하는 것','군집이 예쁘게 나뉘는가보다, 군집 전환 후보가 실제 사건을 같은 관측 예산으로 더 잘 보여주는가가 중요하다.')

    g.page('개념 확대 - 인접 차이와 앞뒤 평균','원리 설명용 가상 특징 값. 손 움직임 같은 순간 변화와 남는 상태 차이를 구분하는 예다.')
    tx=np.arange(40,60.5,.5);yy=np.where(tx<50,.35,.66)+.045*np.sin(tx*4);yy[np.argmin(abs(tx-47))]=.91
    def px(t):return 90+(t-40)/20*780
    def py(value):return 430-value*235
    g.rect(px(45),185,px(50)-px(45),270,'#E0EAFE');g.rect(px(50),185,px(55)-px(50),270,'#DDEFEA')
    for i in range(1,len(tx)):g.line(px(tx[i-1]),py(yy[i-1]),px(tx[i]),py(yy[i]),INK,2)
    g.line(px(50),180,px(50),455,ORANGE,2)
    for t in [40,45,47,50,55,60]:g.txt(px(t)-8,465,str(t)+'s',11,MUTED)
    g.txt(px(45)+12,200,'직전 5초',16,BLUE,True);g.txt(px(50)+12,200,'직후 5초',16,TEAL,True)
    g.txt(px(47)-102,160,'순간 움직임 봉우리',15,INK,True);g.txt(px(50)+10,430,'남는 상태 변화',14,ORANGE,True)
    for mask,col in [((tx>=45)&(tx<50),BLUE),((tx>=50)&(tx<55),TEAL)]:
        mean=float(yy[mask].mean());a=float(tx[mask][0]);b=float(tx[mask][-1]);g.line(px(a),py(mean),px(b+.5),py(mean),col,4)
    g.para(48,520,'인접 차분은 47초의 한 번 큰 움직임에도 반응한다. 앞뒤 평균은 여러 프레임을 묶어 50초 전후에 남는 차이를 비교한다. 반대로 창 안의 짧은 사건은 평균에 묻힐 수 있다.',860,16)

    for m in METHODS:g.method(m,done)

    g.page('용어 사전 1 - 데이터와 시간','처음 읽을 때 헷갈리기 쉬운 단어를 실제 벤치 역할에 연결한다.')
    terms=[('S1 / S2','S1은 후보 선택, S2는 선택된 이미지의 내용 판독. S1 관측 점수와 S2 판독 정확도는 다르다.'),('정답 / 참조 라벨','성능을 비교할 기준. 이번 것은 저장된 사람 검수 기록에 근거하며, 평가자 간 일치도는 아직 없다.'),('개발 / 평가','개발 자료로 설정·후속 후보를 고르고 평가 자료에서 확인. 평가 결과를 보고 설정을 바꾸면 새 검증이 필요하다.'),('fps / 분석 격자','1초에 보는 프레임 수. 2fps는 0.5초 간격이다. 원본 30fps를 전부 읽는 것과 다르다.'),('시간창 / NMS','시간창은 비교에 쓰는 앞뒤 길이. NMS는 가까운 후보가 예산을 독점하지 않게 하는 최소 간격 규칙.'),('오프라인 / 실시간','영상 뒤쪽 정보까지 쓰면 오프라인. 미래 프레임을 보는 결과로 실시간 지연을 주장할 수 없다.')]
    y=155
    for a,b in terms:g.txt(48,y,a,15,BLUE,True);y=g.para(248,y,b,660,14)+23

    g.page('용어 사전 2 - 성능과 비용','수치가 높을 때 무엇이 좋아졌는지, 무엇은 아직 모르는지 구분한다.')
    terms=[('micro / macro','micro는 경계 개수를 합쳐 계산. S1 macro는 영상별 비율의 평균이다. S2 mIoU는 행동 범주별 IoU의 평균으로, 평균 내는 단위가 다르다.'),('정밀도 / 재현율 / F1','낸 후보 중 맞은 비율 / 정답 중 찾은 비율 / 두 비율의 조화평균. 고정 K의 후보 진단에서 사용한다.'),('IoU','두 영역 또는 시간 구간의 교집합 / 합집합. 팬 위치 평가와 행동 구간 평가의 IoU는 대상이 다르다.'),('소거 실험 / 고정 요인','특징 하나를 빼거나 지속성 결합을 끄는 비교. 나머지를 그대로 유지해야 원인을 해석할 수 있다.'),('토큰 / 호출 / 재시도','모델의 실제 사용량·요청 수·실패 후 다시 보낸 수. 프레임 감소율은 실제 토큰/금액 감소율과 같지 않다.'),('해시 / seed / 실행 ID','해시는 같은 파일인지 확인하는 지문. seed는 무작위 선택 재현 설정. 실행 ID는 입력·코드·설정·결과를 묶는 이름.')]
    y=155
    for a,b in terms:g.txt(48,y,a,15,BLUE,True);y=g.para(248,y,b,660,14)+23

    g.page('모델 이름과 설정 읽는 법','모델 종류, 가중치, 전처리, 난수 설정은 서로 다른 항목이다.')
    terms=[('ViT-B-16','Vision Transformer의 base 크기, 16픽셀 패치 모델. 이미지를 작은 패치로 나눠 관계를 학습한다. 후보 개수나 샘플 간격을 뜻하지 않는다.'),('LAION2B 가중치 태그','이번 CLIP은 laion2b_s34b_b88k 가중치를 쓴다. 같은 ViT 구조라도 학습된 가중치가 다르면 다른 조건이다.'),('DINOv2-base / patch 평균','DINOv2의 base 모델. 각 이미지 패치에서 얻은 벡터를 평균 내 한 프레임의 벡터로 만든 뒤 길이를 정규화한다.'),('공식 전처리 / 중심 crop','모델 입력 크기에 맞게 확대·축소하고 중심을 잘라낸다. 전체 화면 색 특징과 보는 범위가 달라 순수 특징 차이만 분리한 비교는 아니다.'),('seed / n_init','seed=0은 무작위 초기화 재현 설정. K-means n_init=10은 서로 다른 시작점으로 10회 초기화한 뒤 더 적합한 군집화를 선택하는 설정이다.'),('CPU / 추출 시간','이번 장치는 CPU다. 저장된 경과 시간에는 이미지 처리와 두 임베딩 모델이 함께 포함되며, 모델 하나의 순수 추론 지연은 별도 미측정이다.')]
    y=155
    for a,b in terms:g.txt(48,y,a,15,BLUE,True);y=g.para(248,y,b,660,14)+23

    g.page('실측 결과 - 같은 B의 경계 전후 관측률','측정 결과. 평가 영상만 표시하며 개발 자료는 순위 집계에서 제외한다.')
    table=stats(rows,'evaluation',.5)
    if table:
        # Restrict to methods measured on all evaluation videos.
        table=[r for r in table if r['n']==len(evals)]
        best=table[:10]
        for i,r in enumerate(best):
            y=157+i*37;g.txt(46,y,r['method'],12)
            g.rect(275,y+2,440*r['score'],23,'#4B7FE0' if r['method']!='uniform' else '#49A6A4')
            g.txt(730,y,f"{r['score']:.1%}  ({r['hits']}/{r['refs']})",12)
        g.para(48,548,f'0.5장/초 상당. 각 방법의 평가 영상 수={len(evals)}. 상위 10개 표시. 정답 분모가 동일한 결과만 함께 비교한다. 파라미터 변형을 많이 비교했으므로 이 순위 자체가 최종 채택을 확정하지 않는다.',860,14)
    else:g.para(48,180,'현재 실행이 진행 중이다. 완료되지 않은 결과를 만들어 채우지 않는다. JSON/CSV와 다음 PDF 갱신에서 실제 수치를 확인한다.',860,18)

    g.page('예산-관측 곡선 - 비용을 늘리면 무엇이 달라지나','측정 결과. x축은 입력 프레임 수/초 상당, y축은 평가 경계 전후 관측률이다.')
    methods=['uniform','gray_adjacent','hsv_full','lab_tw5','pmsc_full_w5','clip_tw5','dino_tw5']
    palette=['#087D84','#A9B4C2','#DA8935','#2464D8','#7E55B7','#B74577','#4F864B']
    x0,y0=90,540;ww,hh=590,340
    for val in [0,.25,.5,.75,1]:
        yy=y0-hh*val;g.line(x0,yy,x0+ww,yy,'#D5DFEA',1);g.txt(45,yy-7,f'{val:.0%}',10)
    for i,rate in enumerate(run.RATES):g.txt(x0+i*ww/2-18,555,f'{rate:g}',12)
    for j,method in enumerate(methods):
        points=[]
        for i,rate in enumerate(run.RATES):
            found=next((r for r in stats(rows,'evaluation',rate) if r['method']==method and r['n']==len(evals)),None)
            if found:points.append((x0+i*ww/2,y0-hh*found['score']))
        for a,b in zip(points,points[1:]):g.line(*a,*b,palette[j],3)
        for x,y in points:g.c.setFillColor(HexColor(palette[j]));g.c.circle(x,H-y,4,fill=1,stroke=0)
        g.txt(710,180+j*40,method,12,palette[j],True)
    g.para(95,582,'낮은 예산의 균일 관측률 0%는 전후 프레임 간격 1초 조건 때문이다. 모든 사건을 놓쳤다는 뜻은 아니다. 실제 판독 품질과 토큰은 별도 확인한다.',800,12,MUTED)

    g.page('짧은 투입과 정밀 경계를 같이 보기','측정 결과. 서로 다른 분모와 성공 조건을 가진 두 지표를 한 숫자로 합치지 않는다.')
    selected_methods=['uniform','gray_adjacent','hsv_full','lab_tw5','pmsc_full_w5','clip_tw5']
    y=163
    for method in selected_methods:
        rr=[r for r in rows if r['method']==method and r['split']=='evaluation' and r['frames_per_second_budget']==.5]
        if len(rr)!=len(evals):continue
        obs=sum(r['boundary_observed'] for r in rr);nr=sum(r['n_boundaries'] for r in rr);short=sum(r['short_addition_hit'] for r in rr);ns=sum(r['n_short_additions'] for r in rr)
        g.txt(48,y,method,12,INK,True)
        for j,(a,b,color) in enumerate([(obs,nr,BLUE),(short,ns,TEAL)]):
            g.rect(270,y+j*22,450*a/max(b,1),15,color);g.txt(745,y+j*22-2,f'{a}/{b}  {a/max(b,1):.1%}',11,color)
        y+=65
    g.para(48,572,'파랑=경계 전후 1초 이내 관측. 초록=길이 5초 이하 투입 라벨 구간 안 프레임 존재. 균일 샘플링도 짧은 사건의 일부를 볼 수 있다. 실제 투입 정답의 정확도 한계는 유지한다.',860,12)

    g.page('후보 F1 - 허용오차에 따라 무엇이 달라지나','측정 결과. 분당 3개 요청 후보, 평가 11편. 여기서는 최종 프레임 B 대신 후보 K를 통제한다.')
    for j,tol in enumerate([1,2,5]):g.txt(405+j*155,155,f'±{tol}초 F1',16,BLUE,True)
    yy=211
    for method in ['uniform','gray_adjacent','hsv_full','lab_tw5','pmsc_full_w5','clip_tw5','dino_kmeans']:
        group=[r for r in cand if r['method']==method and r['split']=='evaluation']
        if len({r['video_id'] for r in group})!=len(evals):continue
        g.txt(48,yy+8,method,13,INK,True)
        for j,tol in enumerate([1,2,5]):
            rr=[r for r in group if r['tol_s']==tol];tp=sum(r['tp'] for r in rr);nr=sum(r['n_ref'] for r in rr);nc=sum(r['actual_k'] for r in rr);f1=2*tp/max(nr+nc,1)
            fill=Color(.92-.55*f1,.95-.32*f1,1)
            g.c.setFillColor(fill);g.c.roundRect(390+j*155,H-yy-36,135,36,6,fill=1,stroke=0);g.txt(423+j*155,yy+7,f'{f1:.1%}',14,BLUE,True)
        yy+=49
    g.para(48,580,'±5초는 ±1초보다 넓은 성공 조건이다. 실제 후보 수가 요청 K보다 적으면 실제 수로 정밀도/F1을 계산한다. 이 F1과 경계 전후 관측률은 서로 다른 지표이므로 같은 점수처럼 비교하지 않는다.',860,12)

    g.page('실제 타임라인 - 정답과 선택 프레임을 함께 보기','측정 결과의 한 영상 예시. 선택점이 경계 양쪽에 있는지 직접 확인한다.')
    item=next(v for v in items if v['id']=='dccab305e722');duration=item['duration_s']
    for j,method in enumerate(['uniform','gray_adjacent','lab_tw5','pmsc_full_w5','clip_tw5']):
        p=DATA/'selections'/item['id']/f'{method}_0.5.json'
        if not p.exists():continue
        obj=json.loads(p.read_text(encoding='utf-8'));y=190+j*68;g.txt(45,y-12,method,11)
        g.line(225,y,900,y,MUTED,1)
        for r in item['boundaries']:
            x=225+675*r['time_s']/duration;g.line(x,y-14,x,y+14,ORANGE,1)
        for t in obj['times_s']:
            x=225+675*t/duration;g.c.setFillColor(HexColor(BLUE));g.c.circle(x,H-y,1.5,fill=1,stroke=0)
        for t in [0,30,60,90]:g.txt(225+675*t/duration-5,y+19,str(t)+'s',8,MUTED)
    g.para(48,555,'주황 세로선=참조 경계, 파란 점=실제 선택 프레임. 계란채소치즈볶음 영상의 0.5장/초 상당 예산이다. 선과 점이 겹친 것만으로 성공을 판단하지 않고 경계 양쪽 간격을 계산한다.',860,14)

    g.page('원본 프레임으로 보는 전·중·후','실제 원본 이미지. 모델이 생성한 그림이나 새 라벨이 아니다.')
    from s2_probe import image_at
    from reportlab.lib.utils import ImageReader
    from io import BytesIO
    v=next(v for v in items if v['id']=='dccab305e722')
    for i,(t,label) in enumerate([(4.5,'투입 전 표본'),(5.5,'투입 구간 안 표본'),(6.5,'투입 후 표본')]):
        x=42+i*300;img=image_at(run.ROOT/v['video'],t);g.c.drawImage(ImageReader(BytesIO(img)),x,H-205-165,width=280,height=165,preserveAspectRatio=True,anchor='c');g.txt(x,165,f'{t:.1f}초 / {label}',15,BLUE,True)
    g.para(48,402,'저장된 사람 검수 라벨의 Adding egg 구간은 5.0~6.0초다. 이 예시에서는 5.5초 프레임이 그 구간 안에 있다. 4.5초와 6.5초만 보았다면 투입 전후 모습은 볼 수 있어도 실제 투입 동작은 빠질 수 있다.',860,16)
    g.callout(530,'서로 다른 지표가 필요한 이유','구간 안 포착, 경계 양쪽 관측, 모델의 행동 분류는 다른 질문이다. 하나의 성공률로 세 가지를 대신하지 않는다.')

    g.page('실제 변화 점수 - 높다고 사건 확률은 아니다','계란채소치즈볶음 영상. 방법별 점수는 비교를 위해 영상 내 백분위로 바꾸어 표시했다.')
    f=dict(np.load(DATA/'signals'/f"{v['id']}.npz"))
    for j,method in enumerate(['gray_adjacent','hsv_full','lab_tw5','pmsc_full_w5']):
        y=190+j*88;g.txt(45,y-12,method,11,BLUE,True);g.line(230,y+25,900,y+25,'#CEDBE8',1)
        score=run.rank(f[method]);tt=np.arange(len(score))/2
        for ref in v['boundaries']:
            x=230+670*ref['time_s']/v['duration_s'];g.line(x,y-28,x,y+27,'#EAC69E',1)
        for i in range(1,len(score)):g.line(230+670*tt[i-1]/v['duration_s'],y+24-52*score[i-1],230+670*tt[i]/v['duration_s'],y+24-52*score[i],BLUE,1)
    g.para(48,575,'주황선=참조 경계. 차분은 순간 움직임, 앞뒤 비교는 전후 상태 차이에 반응한다. 점수의 백분위는 후보 우선순위이며, 사건이 일어날 확률이나 모델 확신도가 아니다.',860,13)

    g.page('S2의 범주와 복원 규칙','이번 S2는 제품 전체 파이프라인의 재현이 아니라, 동일 입력 예산의 거친 행동 분류 탐색 실험이다.')
    g.flow(['선택 이미지 개별 분류','다음 관측까지 범주 유지','0.5초 참조 격자와 비교'],155)
    g.para(48,260,'범주: 투입 / 젓기·볶기 등 능동 조작 / 대기·가열 / 화구 조절 / 이동·종료 / 기타 / 불명. 원래 라벨 문장을 명시한 문자열 규칙으로 연결하며, 참조 범주가 불명인 시점은 평가에서 제외한다.',860,16)
    g.para(48,355,'정확도 = 예측 범주가 맞은 유효 참조 시점 / 전체 유효 참조 시점. mIoU는 범주별 시간 격자 IoU의 평균이다. 긴 상태가 많은 데이터에서는 두 값이 다르게 움직일 수 있다.',860,16)
    g.callout(485,'관측 점수와 S2 점수가 다른 이유','가상 예: 5.5초의 투입 프레임만 보고 다음 관측이 10초라면, 단순 유지 규칙은 투입을 너무 길게 복원할 수 있다. 선택 방식과 시간 복원 규칙을 함께 검증해야 한다.')
    g.para(48,589,'조건: 0.25장/초 상당, 이미지 긴 변 640px, 12장 배치, temperature=0, 반복 1회. 모든 재료명·레시피 단계·정밀 경계의 정확도와 구분한다.',860,12,MUTED)

    g.page('후속 S2 확인 - 잘 보이면 잘 읽는가','0.25장/초 상당 입력. 새 호출은 Gemini 3.8 Flash / thinking medium. 관측 평가와 모델 판독을 구분한다.')
    s2=DATA/'s2/summary.json'
    if s2.exists():
        obj=json.loads(s2.read_text(encoding='utf-8'))
        g.para(48,151,f"실측: {obj['videos']}편 · 유효 배치 {obj['successful_batches']}개 · 실패 {obj['failed_attempts']}회 포함 {obj['calls']}요청. API 사전 점검 1회는 별도.",860,15)
        g.para(48,193,'개발 결과가 완료된 주 비교 후보에서 두 방법을 선택했다. 거친 행동 분류의 휴리스틱 참조를 쓰는 탐색 실험이며, 레시피 전체 라벨 정확도로 해석하지 않는다.',860,14)
        y=275
        for r in obj['results']:
            total=math.ceil(next(v['duration_s'] for v in items if v['id']==r['video_id'])*2)
            g.txt(48,y,f"{r['video_id']} / {r['method']}",11);g.txt(445,y,f"정확도 {r['accuracy']:.1%}",11,BLUE);g.txt(585,y,f"mIoU {r['macro_iou']:.1%}",11,TEAL);g.txt(730,y,f"유효참조 {r['valid_reference_grid_points']}/{total}",10,MUTED);y+=28
        g.para(48,550,f"실제 사용량: 입력 {obj['usage']['promptTokenCount']:,}, 출력 {obj['usage']['candidatesTokenCount']:,}, thinking {obj['usage']['thoughtsTokenCount']:,} 토큰. 합계는 제공자 totalTokenCount를 별도 기록한다. 사용량 누락 {obj['missing_usage_calls']}회.",860,12)
        g.para(48,598,'AI 초안에서 사람이 검수한 참조와 같은 계열 모델을 쓰므로 완전히 독립된 정답 평가가 아니며, 모델/요리 일반화를 주장하지 않는다.',860,10,MUTED)
    else:
        g.flow(['개발 결과로 후보 선택','균일 + 상위 2개','같은 판독 규칙'],160)
        g.para(48,265,'S2는 S1 결과의 독립 확인이다. 정답 경계나 정답 라벨을 프롬프트에 넘기지 않고 같은 이미지 크기·배치·프롬프트·분류 기준을 사용한다.',860,17)
        g.para(48,365,'이미지와 실제 모델 응답, 보고된 모델 버전, thinking 설정, 입력/출력/추론 토큰, 재시도와 유효성 검증을 남긴다. API 오류가 있으면 다른 모델로 바꾸지 않고 실패 증거를 보존한다.',860,17)
        g.callout(520,'현재 스냅샷','S2 결과 파일이 아직 없다. 관측 프레임 감소만으로 실제 API 비용 절감이나 판독 정확도 향상을 주장하지 않는다.')

    g.page('전체 주 후보의 S2 추가 확인','0.25장/초 상당 입력. 개발 2편의 다섯 주 후보 전체에서 선정했고 초기 균일 배치는 재사용한다.')
    finalfile=DATA/'s2_finalists/summary.json'
    if finalfile.exists():
        extra=json.loads(finalfile.read_text(encoding='utf-8'));original=json.loads((DATA/'s2/summary.json').read_text(encoding='utf-8'));merged=original['results']+extra['results']
        choices=['uniform','lab_tw5','pmsc_full_w5','clip_tw5','dino_tw5'];colors=['#087D84','#9AA7B8','#C0A17A','#2464D8','#7955AA'];vids=['dccab305e722','ca2f567d41c9','4dfe8fdaf17a']
        for val in [0,.25,.5,.75,1]:
            y=520-val*300;g.line(110,y,700,y,'#D5DFEA',1);g.txt(58,y-8,f'{val:.0%}',11,MUTED)
        for i,label in enumerate(['계란채소치즈','리조또','파스타']):g.txt(135+i*260,540,label,12)
        for j,m in enumerate(choices):
            points=[]
            for i,vid in enumerate(vids):
                rr=next((r for r in merged if r['video_id']==vid and r['method']==m),None)
                if rr:points.append((160+i*260,520-rr['macro_iou']*300))
            for a,b in zip(points,points[1:]):g.line(*a,*b,colors[j],3)
            for x,y in points:g.c.setFillColor(HexColor(colors[j]));g.c.circle(x,H-y,4,fill=1,stroke=0)
            g.txt(735,230+j*42,m,12,colors[j],True)
            vals=[next((r['macro_iou'] for r in merged if r['method']==m and r['video_id']==vid),None) for vid in vids]
            g.txt(735,248+j*42,' / '.join(f'{v:.3f}' if v is not None else '미측정' for v in vals),10,colors[j])
        g.txt(735,195,'계란 / 리조또 / 파스타',10,MUTED)
        g.para(48,154,'세로축: 영상별 거친 행동 범주의 mIoU. 개발 관측률로 선정된 최종 후보는 '+', '.join(extra['comparison_methods'][1:])+'이며, 초기 두 비교도 숨기지 않고 함께 표시한다.',860,13)
        g.para(48,590,f"추가 실제 요청 {extra['calls']}회(실패 {extra['failed_attempts']}회 포함). 기존 균일 요청은 재청구/재집계하지 않는다. 3편·1회 탐색 결과이며 제품 전체 S2 성능은 아니다.",860,12,MUTED)
    else:
        g.para(48,175,'추가 S2 확인이 진행 중이다. 개발 관측률은 DINO 앞뒤 비교 19/43, CLIP 앞뒤 비교 18/43, PMSC 16/43, Lab 15/43, HSV 14/43이다. 후보 선정에는 평가 영상 점수를 사용하지 않았다.',860,18)
        g.flow(['개발에서 DINO·CLIP 선정','기존 균일 결과 재사용','같은 3편·같은 B로 비교'],350)
        g.callout(510,'진행 중 결과를 채워 넣지 않기','각 이미지와 실제 응답·사용량은 별도 s2_finalists 경로에 저장한다. 해당 영상의 선택 프레임이 준비되면 이어서 판독한다.')

    g.page('시간 비용 읽기 - 무엇을 실제로 측정했나','병렬 작업이 겹치므로 아래 누계를 전체 실행 시간이나 격리된 배포 지연으로 더하지 않는다.')
    events=[json.loads(s) for s in (DATA/'events.jsonl').read_text(encoding='utf-8').splitlines()];features=[r for r in events if r['event']=='features_completed'];extract_seconds=sum(r['seconds'] for r in features)
    emfile=DATA/'embedding/timing.json';etimes=json.loads(emfile.read_text(encoding='utf-8')) if emfile.exists() else []
    rr=[]
    for folder in ['s2','s2_finalists']:
        for file in (DATA/folder/'calls').rglob('receipt.json'):rr.append(json.loads(file.read_text(encoding='utf-8')))
    measured=[r['elapsed_s'] for r in rr if r.get('elapsed_s') is not None]
    boxes=[('공통 비모델 특징',f"{len(features)}편 / 작업별 경과 {extract_seconds/60:.1f}분 누계",'모든 색·질감·형상 특징을 함께 계산한다. 단일 차분만 쓰는 최소 구현 시간은 아니다.'),('CLIP + DINO 추출',f"완료 {len(etimes)}/13편 / {sum(r['seconds'] for r in etimes)/60:.1f}분 누계",'두 모델과 이미지 전처리를 합친 CPU 작업 시간이다. 모델 로딩·중단 시도 및 모델별 순수 지연은 별도 미측정.'),('Gemini HTTP 요청',f"실측 {len(measured)}/{len(rr)}회 / {sum(measured)/60:.1f}분 누계",'이미지 추출·JPEG 준비 시간은 요청 경과 시간 밖이다. 복원 불가한 실패 경과 시간은 null로 유지한다.')]
    y=157
    for title,value,desc in boxes:
        g.rect(42,y,876,128);g.txt(60,y+15,title,18,BLUE,True);g.txt(60,y+49,value,17,TEAL,True);g.para(60,y+83,desc,840,12);y+=143

    g.page('모델 사용량 - 실패도 비용에서 지우지 않는다','생성형 판독: Gemini 3.8 Flash / thinking medium. 기존 균일 응답의 재사용은 중복 청구·집계하지 않는다.')
    combined_path=DATA/'s2_comparison_summary.json'
    if combined_path.exists():
        combined=json.loads(combined_path.read_text(encoding='utf-8'));use=combined['usage']
        g.para(48,155,f"실제 벤치 요청 {combined['actual_benchmark_requests']}회 = 유효 배치 {combined['successful_batches']}개 + 실패 시도 {combined['failed_attempts']}회. 별도 API 사전 점검 1회는 아래 토큰 합계에서 제외했다.",860,17)
        labels=[('입력','promptTokenCount'),('응답 출력','candidatesTokenCount'),('thinking','thoughtsTokenCount'),('제공자 total','totalTokenCount')]
        for i,(name,key) in enumerate(labels):
            x=45+i*225;g.rect(x,265,210,125);g.txt(x+16,281,name,16,TEAL,True);value=f"{use[key]:,}" if use[key] is not None else '미측정';g.txt(x+16,323,value,25,BLUE,True)
        g.para(48,430,'단위는 토큰이다. total은 제공자가 보고한 값을 합산했으며 thinking을 다시 더하지 않는다. 원본 응답과 요청별 영수증, 형식 검증 실패·재시도 기록을 보존했다.',860,16)
        g.para(48,520,'요청별 출력 한도는 기본 4096토큰이며 형식 실패 시 8192·16384 상한의 제한된 재시도만 허용했다. 모델과 thinking은 바꾸지 않았다. 실제 금액과 CPU 전력 비용은 미측정이다.',860,15)
    else:g.para(48,175,'완료된 요청의 원본 사용량을 합산하는 중이다. 미확보 값을 0으로 채우지 않는다.',860,18)

    g.page('입력 목록 - 영상마다 무엇을 평가했나','해시는 원본과 정답 버전을 고정한다. 모든 원본을 재인코딩하거나 라벨을 수정하지 않았다.')
    y=151
    for v in items:
        label=v['title'].split('_')[0];name=f"{label} / {v['id']}"
        g.txt(48,y,name,12,INK,True);g.txt(430,y,'개발' if v['split']=='development' else '평가',12,TEAL)
        g.txt(505,y,f"{v['duration_s']/60:.2f}분",12);g.txt(610,y,f"경계 {len(v['boundaries'])}개",12);g.txt(735,y,v['reference_type'],10,MUTED);y+=31
    g.para(48,580,'직접 사람 라벨과 human_reviewed_ai는 출처가 다르다. raw 결과에 reference_type을 보존하며, 특정 요리·주방에 대한 우위를 일반화하지 않는다.',860,12)

    g.page('재현·한계·다음 결정','실행 결과를 숨기지 않고 원시 기록과 설명을 같은 실험 경로에 남긴다.')
    g.para(48,151,'실험 경로: experiments/boundary_detection/20261016_S15P31E109-31_weekend\n실행 ID: 20261016_initial\nprotocol.json: 코드/입력/라벨 해시와 고정 규칙\nfeatures, signals, embedding: 실제 특징과 모델 식별\nselections: 방법·예산별 선택 시각과 경계별 관측 여부\nresults.json / CSV: 영상별 결과와 후보 매칭\nJira: https://ssafy.atlassian.net/browse/S15P31E109-31',860,14)
    g.callout(405,'이번 결과로 결정할 것','어떤 S1과 예산이 후보인지, 어떤 사건을 계속 놓치는지 선택한다. 미측정 팬 추적·짧은 실제 투입 정답·사람 간 경계 차이는 별도 후속 과제다.')
    g.para(48,515,'구현 근거: 기존 s1bench.py·s1eval.py와 persistent_multivariate_20261015/run_experiment.py. 원 구현과 다른 부분은 본문에 표시했다. Gemini 설정 근거: Google 공식 Thinking 문서 (ai.google.dev/gemini-api/docs/generate-content/thinking). 모델 가중치와 전처리는 실제 로딩 기록에 남긴다.',860,13,MUTED)
    g.txt(48,611,'Jira 실험 기록 열기',11,BLUE,True);g.c.linkURL('https://ssafy.atlassian.net/browse/S15P31E109-31',(48,H-628,200,H-610),relative=0)
    g.txt(290,611,'Git 브랜치와 실험 파일 열기',11,BLUE,True);g.c.linkURL('https://lab.ssafy.com/s15-final/S15P31E109/-/tree/codex/s1-weekend-benchmark-20261016',(290,H-628,520,H-610),relative=0)
    g.c.save();print(f'Created {g.n} pages: {OUT}')
if __name__=='__main__':main()
