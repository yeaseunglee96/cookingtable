
# Resolve shared imports after the workspace folder migration.
import sys as _workspace_sys
from pathlib import Path as _WorkspacePath
_WORKSPACE_ROOT = next(p for p in _WorkspacePath(__file__).resolve().parents if (p / 'AGENTS.md').is_file())
for _directory in ["experiments/archive/legacy/scripts","tools/dataset","tools/reports","tools/handoff","tests/legacy","tools/database","presentations/tools","methods/baseline"]:
    _workspace_sys.path.insert(0, str(_WORKSPACE_ROOT / _directory))

from path_support import rebase
"""Reproducible Korean synthesis of supplied PDFs and repository experiments."""
import csv, hashlib, json, shutil
from pathlib import Path
from xml.sax.saxutils import escape
from reportlab.pdfgen import canvas
from reportlab.platypus import SimpleDocTemplate, Paragraph, Table, TableStyle, Spacer, PageBreak
from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.enums import TA_LEFT

ROOT=next(p for p in Path(__file__).resolve().parents if (p / 'AGENTS.md').is_file())
OUT=ROOT/'docs/reports/pdf/methodology_benchmark_20261013'
OUT.mkdir(parents=True,exist_ok=True)
pdfmetrics.registerFont(TTFont('Ko','C:/Windows/Fonts/malgun.ttf'))
pdfmetrics.registerFont(TTFont('KoBold','C:/Windows/Fonts/malgunbd.ttf'))
BLUE=colors.HexColor('#173E62'); TEAL=colors.HexColor('#087F83')
styles={
 'title':ParagraphStyle('title',fontName='KoBold',fontSize=23,leading=30,textColor=BLUE,spaceAfter=16),
 'head':ParagraphStyle('head',fontName='KoBold',fontSize=17,leading=23,textColor=BLUE,spaceAfter=12),
 'body':ParagraphStyle('body',fontName='Ko',fontSize=9.5,leading=15,spaceAfter=8,wordWrap='CJK'),
 'small':ParagraphStyle('small',fontName='Ko',fontSize=8,leading=12,spaceAfter=6,wordWrap='CJK'),
 'cell':ParagraphStyle('cell',fontName='Ko',fontSize=8,leading=11,wordWrap='CJK'),
 'th':ParagraphStyle('th',fontName='KoBold',fontSize=8,leading=11,textColor=colors.white,wordWrap='CJK')}
story=[]; exports=[]; sources=[]
def read(rel):
 p=ROOT/rel
 sources.append({'path':rel,'sha256':hashlib.sha256(p.read_bytes()).hexdigest()})
 return rebase(json.loads(p.read_text(encoding='utf-8')))
def p(text,style='body'): return Paragraph(escape(str(text)).replace('\n','<br/>'),styles[style])
def para(text,style='body'): story.append(p(text,style))
def page(title):
 if story: story.append(PageBreak())
 para(title,'head')
def table(headers,rows,widths=None,label=None):
 data=[[p(x,'th') for x in headers]]+[[p(x,'cell') for x in row] for row in rows]
 t=Table(data,colWidths=widths or [756/len(headers)]*len(headers),repeatRows=1,hAlign='LEFT')
 t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),BLUE),('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,colors.HexColor('#F0F5F8')]),('VALIGN',(0,0),(-1,-1),'TOP'),('LEFTPADDING',(0,0),(-1,-1),7),('RIGHTPADDING',(0,0),(-1,-1),7),('TOPPADDING',(0,0),(-1,-1),5),('BOTTOMPADDING',(0,0),(-1,-1),5),('LINEBELOW',(0,0),(-1,0),1,TEAL)]))
 story.append(t);story.append(Spacer(1,10))
 if label:
  fn=OUT/(label+'.csv')
  with fn.open('w',encoding='utf-8-sig',newline='') as f:
   w=csv.writer(f);w.writerow(headers);w.writerows(rows)
  exports.append(fn.name)
def note(text):para(text,'small')
def fmt(x,n=3):return '미측정' if x is None else f'{x:.{n}f}'

for name in ['charts-ko.pdf',next(Path('C:/Users/SSAFY/Downloads').glob('S1_*.pdf')).name]:
 src=Path('C:/Users/SSAFY/Downloads')/name
 dest=OUT/'sources'/name;dest.parent.mkdir(exist_ok=True);shutil.copy2(src,dest)
 sources.append({'path':str(src),'copy':'sources/'+name,'sha256':hashlib.sha256(src.read_bytes()).hexdigest()})

para('영상 분석 방법론\n통합 벤치마크 보고서','title')
para('경계 탐지 · 프레임 선택 · 이미지 합성 · 의미 보존','head')
para('2026-10-13 | 제공 PDF 2종 + 저장소 실험 결과 | 새 모델 호출 없이 기존 증거를 통합')
table(['질문','현재 증거로 내릴 수 있는 판단'],[
 ['S1 후보 탐지를 바꿀까?','팀 영상에서는 5초 앞뒤 평균 비교가 인접 프레임 차이보다 유망하다. HSV는 저비용 기준선, CLIP은 짧은 투입·외형 변화 후보로 우선 검증한다.'],
 ['GEBD 계열은 어떤가?','일반 GEBD와 요리 영상의 순위가 달라진다. RBF PELT가 두 PDF A 데이터에서 최고 F1이지만 후보 수와 같은 데이터 내 튜닝 효과를 통제하지 않았다.'],
 ['1080p를 줄이면 의미가 보존되나?','36프레임 파일럿에서는 480p 개별 입력이 66.75% 입력 토큰을 줄이며 높은 원본 응답 일치도를 보였다. 사람 정답 정확도나 단계 누락률을 입증한 결과는 아니다.'],
 ['4장·9장 합성은?','9장 합성이 비용에 유리했다. 4장 합성은 장면 경계 혼입과 실행별 토큰 이상이 있어 유효 응답 비율을 함께 봐야 한다.'],
 ['단계 누락은 해결됐나?','아니다. 경계 F1, 긴 상태 구간 정확도, 원본 모델 응답 일치도만으로 짧은 필수 단계의 존재를 보장할 수 없다. 전체 영상 사람 정답과 누락 지표가 필요하다.']],[150,606])
note('판단 강도: 개발 실험과 파일럿의 우선순위 제안이다. 독립 평가 집합·신뢰구간·사람 검증이 없는 결과를 최종 우승 방법이나 운영 정확도로 표현하지 않는다.')

page('01  비교 범위와 정답의 차이')
table(['증거','표본 / 입력','정답 / 지표','직접 비교 범위'],[
 ['A: charts-ko.pdf','GEBD 99클립, 1fps\n요리 1영상, 401프레임','GEBD F1@상대 허용오차 .05\n요리 35경계, ±2초 F1','같은 데이터 내 방법별 설정 비교. 최고 설정이 동일 평가 데이터에서 선택됨.'],
 ['B: S1 앞뒤구간 보고','팀 영상 10개, 44,002초\n2fps 88,003프레임','Luna 보정 2,036경계\n±2/5초 micro R/P, AUC','같은 후보 수 1/2/3/4/6개/분. 전체 사람 정답이 아니며 이전 선별 밖 사건은 제외될 수 있음.'],
 ['C: 저장소 S1/S2 진단','고정 카메라 10클립 + 불고기 1영상','개발용 3사건의 시작/끝 6경계\n불고기 7개 큰 단계','같은 프레임 예산의 관측 구간 폭 비교. 독립적인 행동 인식 정답이 아님.'],
 ['D: 1080p 이미지 입력','동일 36프레임, 11조건×2회','원본 1080p 모델 응답 대비 일치\n실측 사용량·스키마 유효성','원본과 축소·합성의 비용/응답 일치. 사람 정답 정확도와 구분.'],
 ['E: 처리 속도 / 통합 분석','10클립 처리 속도, 전체 LFS 분석','런타임·프레임·토큰 / 개발 참조','속도와 사용량 검증 가능. 방법 간 의미 정확도에는 별도 정답 필요.']],[100,195,225,236])
para('수치 해석 규칙: R은 recall, P는 precision이다. 소수 .297은 29.7%이다. +0.080은 +8.0%p이며 상대 개선 +36.9%와 다르다. 후보 수, 실제 선택 프레임 수, 입력 토큰 수는 서로 다른 예산이다.')
para('A의 280/560 tokens는 임베딩 생성 이미지 인코딩 한도이며 출력 벡터는 둘 다 768차원이다. D의 tokens는 gpt-6-luna 호출 영수증의 입력 사용량이다. cached input은 input의 부분집합이므로 더하지 않는다.')
note('출처: A p1-6; B p3, p5-8, p11; 저장소 summary/comparison 및 manifest.json. B가 기재한 experiments/s1_two_window_20261013 원시 파일은 현재 저장소에서 발견되지 않아 PDF 수치를 재계산하지 못했다.')

gebd=[['RBF kernel PELT',.726,791],['Every sampled interior boundary',.719,869],['K-means temporal tree',.712,780],['RBF temporal tree',.710,780],['L2 temporal tree',.710,780],['K-means',.704,719],['Timestamp-weighted K-means',.704,719],['Uniform 8 candidates',.703,772],['Uniform baseline',.626,492],['RTP-inspired',.607,473],['Visual-change peaks',.592,310],['L2 PELT',.519,230],['TW-FINCH',.519,213],['Binary segmentation',.516,224],['Bottom-up segmentation',.516,229],['Sliding-window detection',.364,124],['Graph adaptation',.238,71]]
page('02  일반 GEBD: 전체 17개 방법')
table(['방법','최고 F1@.05','총 후보 수'],[[a,fmt(b),c]for a,b,c in gebd],[440,158,158],'A_GEBD_all_methods')
note('A p1. 99클립, 1fps, 280-token cap. 후보 수가 71-869로 크게 다르다. 전체 내부 경계를 제출해도 F1 .719이므로 최고 F1만으로 선택 효율이 높다고 판단하기 어렵다. Graph는 permutation-test adaptation이며 원 논문의 정식 모델 성능으로 해석하지 않는다.')

cook=[['RBF kernel PELT',.659,50],['TW-FINCH',.629,54],['Binary segmentation',.596,59],['Sliding-window detection',.582,44],['L2 PELT',.580,65],['Bottom-up segmentation',.565,57],['RBF temporal tree',.565,50],['L2 temporal tree',.565,50],['Timestamp-weighted K-means',.520,65],['RTP-inspired',.500,33],['K-means',.470,80],['K-means temporal tree',.376,50],['Graph adaptation',.182,9]]
page('03  요리 영상: 전체 13개 방법')
table(['방법','최고 F1 ±2초','후보 수'],[[a,fmt(b),c]for a,b,c in cook],[440,158,158],'A_cooking_all_methods')
para('일반 GEBD에서 F1 .519였던 TW-FINCH가 요리 1영상에서는 .629로 2위였다. 이 변화는 데이터 특성과 평가 허용오차에 민감함을 보여준다. 두 F1을 같은 난이도 지표로 비교하지 않는다.')
note('A p2. 401프레임·35경계·1fps·280 cap. 각 방법의 최적 설정이 동일 영상에서 선택되어 신규 영상 성능을 낙관할 수 있다. 시간 순서를 가진 트리, 군집, 분할기의 정확한 하이퍼파라미터 및 원시 후보 시각은 제공되지 않았다.')

page('04  후보 예산과 인코딩 한도')
table(['GEBD 설정','후보 수','P','R'],[['RBF PELT 최고 F1',791,.602,.915],['RBF tree cap 2',198,.763,.380],['RBF tree cap 3',297,.721,.518],['RBF tree cap 5',494,.640,.687],['RBF tree cap 8',780,.594,.884],['TW-FINCH finest native level',213,.751,.396],['Graph best F1',71,.761,.141],['Graph default style',21,.857,.043]],[330,142,142,142],'A_candidate_tradeoff')
table(['요리 방법','280 cap F1','560 cap F1','차이 (560-280)'],[[a,fmt(b),fmt(c),f'{c-b:+.3f}']for a,b,c in [('K-means',.470,.457),('L2 PELT',.580,.560),('RTP-inspired',.500,.562),('RBF PELT',.659,.568),('Sliding-window',.582,.611),('Binary segmentation',.596,.587),('Bottom-up',.565,.523),('Timestamp-weighted K-means',.520,.486)]],[330,142,142,142],'A_encoding_cap')
note('A p3-6. 높은 P만 택하면 Graph default R .043처럼 대부분 경계를 놓칠 수 있다. 560 cap은 RTP·Sliding-window에는 개선, 나머지 6방법에는 하락이었다. 방법별 재튜닝 결과이므로 해상도만의 순수 효과가 아니다. p3-4의 후보 cap 곡선은 수치 레이블이 없어 임의의 정밀 수치로 전사하지 않았다.')

two=[['Uniform',.198,.362,.350,.219,.194,.204,None],['Gray adjacent top-K',.217,.362,.401,.141,.342,.121,.562],['HS+V adjacent top-K',.215,.359,.415,.215,.192,.197,.588],['Embedding cluster',.160,.278,.349,.131,.167,.162,.528],['Half-half method 3',.132,.227,.347,.131,.105,.131,None],['ABD smoothed adjacent',.169,.269,.390,.134,.220,.185,.547],['HSV two-window 5s',.297,.440,.466,.214,.433,.261,.602],['DINO two-window 5s',.271,.416,.431,.178,.392,.237,.618],['CLIP two-window 5s',.303,.458,.456,.236,.361,.275,.635],['DINO+HSV rank fusion',.306,.447,.475,.199,.451,.249,.620],['HSV two-window minute quota',.263,.402,.452,.204,.357,.250,.602]]
page('05  앞뒤 구간 비교: 전체 11개 방법')
table(['방법','R ±2s','R ±5s','P ±2s','투입 R','꺼냄/정리 R','외형 R','AUC'],[[r[0]]+[fmt(x)for x in r[1:]]for r in two],[245,70,70,70,76,85,70,70],'B_two_window_all_methods')
para('전체 P/R은 micro 집계, 종류별 R은 영상별 macro 평균이다. AUC는 경계 ±1초 대 비경계 >5초 구간의 점수 분리이다. R과 AUC는 다른 질문에 답한다.')
para('HSV 앞뒤 비교는 gray 기준 R .217→.297로 +8.0%p(+36.9% 상대) 개선했다. CLIP은 .303으로 +8.6%p(+39.6% 상대)이다. DINO+HSV .306과 CLIP .303의 차이는 0.3%p이며 유의성 검증이 없다.')
para('짧은 투입에서는 CLIP .236이 가장 높다. HSV .214는 HS+V 인접 .215 및 Uniform .219보다 높지 않다. 꺼냄/정리는 융합 .451, HSV .433이 강하고, 외형 변화는 CLIP .275가 높다. 전체 개선을 모든 종류의 개선으로 일반화하지 않는다.')
note('B p7. 3후보/분, 10영상. Luna가 선별 구간에 대해 보정한 2,036경계이며 사람 정답이 아니다. 튜닝과 평가에 같은 10영상이 사용됐다. 9개 볶음밥은 같은 채널/주방, 1개 스테이크는 촬영 조건이 다르다.')

page('06  앞뒤 비교의 작동 원리와 실패 조건')
para('시각 t의 앞 5초 평균 특징과 뒤 5초 평균 특징의 거리를 계산한다. HSV는 히스토그램 Bhattacharyya 거리, CLIP/DINO는 임베딩 cosine 거리를 사용한다. 2fps에서 각 창은 10샘플이다. ±3초 local NMS 뒤 전체 영상 상위 후보를 고른다.')
table(['변형 / 진단','보고 결과','의미'],[
 ['점수만 교체, 기존 선택 규칙 유지','HS+V .215 → two-window .295','선택 규칙보다 점수 집계 변경이 주 개선 원인'],['선택만 변경, gray 점수 유지','.217 → .224','후보 선택의 단독 효과는 작음'],['NMS 선택 vs 기존 gap 선택','.297 vs .295','큰 성능 차이가 입증되지 않음'],['ABD 5초 smoothing','.169','짧은 투입 신호가 평활화될 수 있음'],['분별 강제 배분','.297 → .263','정적 구간에 예산을 낭비할 수 있음'],['Wok ROI','.293','전체 HSV .297보다 높은 결과는 아님'],['CLIP text state probe','.258','이 데이터에서는 단순 임베딩 거리보다 낮음'],['3초 창','R ±2초 .231','단기 동작 노이즈에 민감'],['10초 창','R ±5초 .475','±2초 값과 직접 비교 불가; 피크 수 부족'],['Foote checkerboard novelty','변형 시도 언급, 수치 미제공','정량 순위를 매길 근거 없음']],[225,205,326],'B_ablations')
para('S2: 10초 균등 보조 샘플 + 후보 ±2초 구간 0.5초 간격. 관측 경계 폭 ≤1초 비율은 gray .205, HSV .274, CLIP .293이다. CLIP은 21,111프레임(전체 2fps 대비 약 24%)이며 실제 VLM 토큰 비용은 이 PDF에서 측정되지 않았다.')
note('B p6, p8-11. 보고된 1,411개 누락 진단은 피크 이동/합침 51%, 예산 탈락 38%, 무신호 11%다. 해당 집계의 정확한 방법 식별은 원시 결과로 재확인이 필요하다. 4-5초 연속 투입이 5초 창에 합쳐질 수 있다. 뒤 5초와 NMS·전역 순위가 필요해 현재 실험은 오프라인이며 온라인 지연 성능이 아니다.')

page('07  기존 S1: HSV·ROI·팬 추적 전체 비교')
pan=[['center_hs',0,3,1],['center_v',0,4,1],['center_hsv',0,3,1],['full_hs',2,3,0],['full_v',0,3,1],['full_hsv',1,4,1],['fixed_hsv',2,2,1],['tracked_hsv',0,2,1],['full_fixed_mean',2,4,1],['full_fixed_max',1,4,1],['full_tracked_mean',2,3,1],['full_tracked_max',0,4,1],['uniform',3,1,1]]
pan_data=read('experiments/frame_sampling/pan_full_hsv/summary.json')['aggregate']
pan_index={(r['cohort'],r['method']):r for r in pan_data if r['density_pm']==3}
pan=[[r[0],pan_index['fixed10',r[0]]['fine_boundaries'],pan_index['bulgogi1',r[0]]['fine_boundaries'],pan_index['fixed10',r[0]]['no_action_sample_events']]for r in pan]
table(['방법','fixed10 fine /6','불고기 fine /7','fixed10 미관측 사건 /3'],pan,[310,142,142,162],'C_pan_roi_methods')
para('동일 프레임 예산: fixed10 999장, 불고기 491장, density 3/분. fine은 시작/끝을 둘러싼 관측 폭 ≤1초이다. fixed10의 6경계는 3사건의 시작·끝이며 6개의 독립 사건이 아니다. 불고기는 작은 반복 투입을 제외한 7개의 큰 단계다.')
para('center는 중앙 ROI, full은 전체 화면, fixed는 첫 프레임 수동 타원, tracked는 LK 팬 테두리 추적이다. HS와 V를 따로 계산한 뒤 평균 순위로 합친 hsv이며 3차원 결합 HSV 히스토그램과 구분한다. mean/max는 전체·팬 신호 융합이다.')
note('출처 C: experiments/frame_sampling/pan_full_hsv/summary.json. 추적 유효 플래그는 실제 팬 영역 IoU 정확도가 아니다. ROI를 좁히면 손·팬 밖 투입 전후 정보를 잃을 수 있다. 전체 HS, uniform, 전체/ROI 융합의 우열은 표본에 따라 바뀐다. hs_v_ablation의 모든 density·ROI·예산 정책 결과는 동봉 raw JSON에 보존했다.')

page('08  후보 배분·지속성: 전체 17개 변형')
variants=['old_center','old_full_hs','old_full_hsv','old_mean','old_max','gap0','partial_full_hsv','partial_mean','quota10','quota20','quota30','even_frames','persist_global','persist_gap0','persist_quota20','persist_max_global','persist_max_quota20']
fx=[0,2,1,2,0,1,1,2,4,2,1,0,2,2,2,1,2]; bg=[3,3,4,3,4,5,4,3,0,1,1,0,5,5,4,4,3]
table(['변형','fixed10 fine /6','불고기 fine /7'],[[v,a,b]for v,a,b in zip(variants,fx,bg)],[440,158,158],'C_allocation_methods')
para('old는 기존 선택, gap0는 최소 간격 제거, partial은 마지막 창 부분 수용, quota10/20/30은 구간별 예산 배분, even_frames는 프레임 균등 분포다. persist는 앞뒤 지속성 점수이며 mean/max는 전체·팬 융합이다. B의 minute quota와 C의 10/20/30초 quota는 같은 정책이 아니다.')
note('출처 C: fc06_budget_diagnosis/summary.json. fixed10 999장, 불고기 491장. FC06 114장 예산에서 중앙 HSV의 21.25초 신호는 431개 중 41순위지만 113장을 사용한 뒤 추가 7장이 필요해 탈락했다. 실패가 알려진 뒤 개발한 정책이다. quota10의 4/6과 불고기 0/7은 한 예시에 맞춘 성공이 일반 성능을 보장하지 않음을 보여준다.')

page('09  프레임 감소와 처리 속도')
table(['특징 선택 방법 (fixed10, 3/분)','선택 프레임','후보 수','정답 성능'],[['gray_diff',977,102,'미측정'],['hsv_hist',962,102,'미측정'],['center_roi_hist',971,102,'미측정'],['gray_roi_meanrank',977,102,'미측정'],['full_roi_meanrank',964,102,'미측정'],['all_meanrank',977,102,'미측정'],['vote2_q95',823,83,'미측정'],['vote3_q95',494,39,'미측정'],['uniform',999,102,'미측정']],[340,130,130,156],'C_feature_methods')
table(['전처리 backend','중앙값 초','동일 프로토콜 기준 배속'],[['OpenCV CPU original',20.112,'1.000'],['OpenCV shared HSV',19.694,'1.021'],['OpenCV OpenCL',25.521,'0.788'],['FFmpeg CPU',18.171,'1.107'],['NVDEC CPU resize',14.717,'1.367'],['NVDEC GPU resize',12.966,'1.551']],[340,180,236],'C_preprocessing')
para('별도 GPU resident gray-diff 실험: CPU 18.541초 → NVDEC+CPU diff 12.572초(1.475배) → NVDEC+GPU diff 11.750초(1.578배). GPU 경로는 이미지 GPU→CPU 전송 222,912,000바이트를 제거하고 점수 15,440바이트만 전송했다. 최대 점수 차이 2.47×10^-8이다.')
note('feature_statistics / preprocessing_benchmark / gpu_resident_diff. 10클립 1,934.97초, 2fps·320×180; 런타임은 RTX 5060 Laptop, 3회·warm cache. GPU 표 두 개는 CPU 기준값이 달라 혼합하지 않는다. 투표는 후보 수가 줄어 같은 예산 비교가 아니다. 프레임 감소는 정확도나 토큰 절약을 직접 의미하지 않는다. HSV 계산·모델 특징 추출 비용은 gray-diff 성능으로 추정하지 않는다.')

page('10  1080p 원본: 축소·개별·4장·9장 합성')
d=read('experiments/image_packing/1080p_packing_20261013/summary.json')
rows=[]
for r in d['rows']:
 rows.append([r['config'],r['images'],f"{r['input_tokens_mean']:,.1f}",f"{100*r['saving_vs_1080_individual']:.2f}%",fmt(r['action_agreement_f1_mean']),fmt(r['reference_event_recall_mean']),f"{r['valid_runs']}/2"])
table(['조건','이미지 수','평균 input','절약','행동 일치 F1','참조 사건 일치','유효'],rows,[220,70,100,80,100,110,76],'D_1080p_packing')
para('동일한 1080p 영상에서 4장면×9프레임=36프레임. 720p 1280×720, 480p 853×480, 360p 640×360으로 원본에서 직접 Lanczos 축소했다. PNG 합성 시 타일을 추가 축소하지 않았다. gpt-6-luna low, 조건당 2회, 총 22회 중 19회 유효다.')
para('행동 F1은 원본 모델 응답과의 일치다. 원본 행은 원본 2회 사이 일치, 나머지는 유효 출력과 원본 2회 참조의 평균이다. 사건 일치는 같은 장면·행동의 시간 겹침에 따른 모델 참조 매칭이며 실제 필수 단계 recall이 아니다.')
note('D summary/verification/protocol. 480_pack4는 두 회 모두 장면 경계를 넘은 사건 때문에 무효. 360_pack4는 evidence 경계까지 감사 후 1회 무효. 무효 응답도 토큰 집계에 포함했다. 720_pack4 입력 41,227 vs 84,110은 같은 입력 해시인데 2배 이상 차이이며 원인 미확인, 삭제·보정하지 않았다. 전송 재시도/HTTPS fallback이 있어 경과 시간은 순수 모델 지연으로 해석하지 않는다.')

page('11  기존 합성 실험과 장면 정렬 효과')
old=read('experiments/image_packing/luna_packing_integrated_20261012/integrated_results.json')
table(['64프레임 조건','평균 input','원본 대비 절약','행동 일치 F1','유효'],[['Original',63174,'0%',.824,'2/2'],['4K / 16 tiles',26988,'57.28%',.753,'2/2'],['4K / 48, height cap 480',21356,'66.19%',.686,'2/2'],['4K / 64, height cap 360',18534,'70.66%',.675,'2/2'],['QHD / 8',38264,'39.43%',.799,'2/2'],['FHD / 8',35728,'43.45%',.787,'2/2'],['FHD / 16',26110,'58.67%',.766,'1/2'],['FHD / 32',20716,'67.21%',.358,'1/2']],[290,110,120,140,96],'D_older_packing')
para('기존 원본은 주로 세로 720×1280과 스테이크 640×352이며 네이티브 1080p 실험이 아니다. height cap 480/360은 높이 기준이므로 최신 480p/360p 조건과 픽셀 의미가 다르다. 기존 F1 집계는 무효 출력이 포함되어 최신 유효 출력만의 F1과 직접 비교하지 않는다.')
table(['장면 정렬 실험','이미지 수','평균 input','행동 일치 F1 / 유효'],[['최신 480_pack4, 장면 경계 혼입',9,34240,'미측정 / 0/2'],['최신 480_pack4_scene_aligned',12,39880,'.728 / 2/2'],['최신 480_pack9, 각 장면 9장',4,27112,'.806 / 2/2']],[340,100,130,186],'D_scene_alignment')
note('장면 정렬은 유효성을 회복했지만 9→12이미지로 수가 늘고 여백·문맥도 달라 순수한 정렬 효과만 분리되지 않았다. 기존 8프레임 비교: native8 input 24,171/F1 .875; pack4 분리 호출 평균 41,911/F1 .826(이상 사용량 포함); pack8 한 장 17,933/.800; pack4 두 장 한 호출 18,891/.773. 단일 QHD 4장 실험도 존재하지만 한 번 호출이며 정확도 비교 근거가 부족하다.')

page('12  통합 파이프라인: 비용 감소와 의미 손실')
tracked=read('experiments/review_loop/bulgogi_tracked/comparison.json')
rr=[]
for name,v in tracked['methods'].items():
 m=v['segment_accuracy'];b=next(x for x in v['boundary_metrics']if x['tolerance_s']==5)
 rr.append([name,v['frame_count'],v['calls'],f"{v['usage']['input_tokens']:,}",fmt(m['duration_weighted_accuracy']),fmt(m['macro_f1']),fmt(b['recall']),fmt(b['f1'])])
table(['불고기 방법','프레임','호출','input','구간 정확도','macro F1','경계 R ±5s','경계 F1'],rr,[105,70,55,110,105,105,105,101],'E_tracked_pipeline')
para('적응형 입력 토큰은 57.26% 감소했다. 하지만 정답은 미리 동결한 개발용 시각 참조이고 영상 1개·방법당 1회이다. 긴 상태의 duration accuracy가 높더라도 작은 기름·마늘·같은 소스 추가는 7개 큰 단계 참조에 포함되지 않아 실제 단계 누락을 측정하지 못한다.')
table(['기존 통합 실험','실제로 확인한 내용','한계'],[['YouTube smoke / bulgogi continuous','503→134, 1,972→207프레임 선택','VLM 0호출. 각각 73.36%/89.50%는 프레임 감소이며 의미 보존은 미검증.'],['불고기 Luna 후보 리뷰','26후보: 상태 변화 4, 동일 상태 동작 21, 불확실 1','모델 판단이며 사람 GT precision 아님.'],['FC06 단일 영상 재관측','4 VLM+2 LLM, 36개 신규 재관측 프레임','16 raw events, 개발 참조 매칭 11. API 토큰 미측정.'],['전체 LFS 10영상','44,007 1fps 격자→23,347선택, 46.95% 감소','선별·재관측·보정 모델 라벨이며 전체 사람 정답 아님.']],[190,266,300])
note('최종 LFS audit: 최신 구간 9,363, 최신 사건 4,794; 최종 분석 624 usage calls, input 21,863,141 / cached 7,714,176 / output 1,680,159. 예비 cooking usage까지 포함하면 input 22,411,707 / output 1,699,206이다. 부분 실행 summary 대신 final_audit/HANDOFF의 완료 수치를 사용했다. B의 44,002초/2,036경계와 서로 다른 시간 격자·주석 집계이므로 같다고 취급하지 않는다.')

page('13  방법론의 장단점과 적용 위치')
table(['방법군','강점 / 용도','약점 / 검증할 점'],[
 ['Gray / HS+V 인접 변화','가벼운 S1 기준선, 저비용 대량 스캔','반복 젓기·조명에 반응, 재료 의미를 직접 알지 못함'],['HSV 앞뒤 평균','학습 없이 지속 상태 변화 후보; 현재 팀 개발 결과 우수','짧은 연속 사건 병합, 가려짐·작은 투입; 미래 프레임 필요'],['CLIP / DINO 앞뒤 평균','시각 특징 변화; CLIP 투입·외형 recall 후보','GPU 특징 추출 비용, 분포 전이, 의미 정답은 여전히 필요'],['PELT / 분할 / temporal tree','변화점과 구간 구조, 후보 cap의 계층적 탐색','개발 데이터 튜닝·예산 의존, 경계가 요리 단계 의미와 동일하지 않음'],['TW-FINCH / 군집 / graph','군집 수준·시간 구조 활용; 요리 TW-FINCH 유망','선택 수준별 recall 변동, adaptation 원 모델과 구분'],['ROI / 추적 / persistence','배경 잡음 축소와 지속 변화 강조','수동 seed·추적 오류, 팬 밖 단서 손실, 표본별 순위 역전'],['Uniform / quota / fallback','시각 변화 무신호 구간에도 관측 제공','짧은 사건 사이를 건너뛸 수 있고 정적 구간 비용 낭비'],['개별 축소 / 합성','VLM 입력 비용 감소와 문맥 묶음','작은 물체·타일 순서·장면 혼입; 유효성 및 사용량 변동'],['AR / TAS / GEBD의 추가 평가','AR은 행동 의미, TAS는 구간·순서, GEBD는 일반 경계 평가 축','이 보고서의 수치로 학습된 AR/TAS 시스템 성능을 입증하지 않음']],[190,278,288])
para('적용 제안: S1의 HSV 앞뒤 비교를 저비용 기준으로 유지하면서 CLIP 또는 경계 후보의 추가 효과를 예산을 맞춰 검증한다. S2는 시간 순서와 장면 경계를 보존한다. S3 입력은 480p 개별과 9장 장면별 합성을 후보로 두고, 중요·불확실 구간은 원본 해상도 재관측한다. 이는 다음 실험 설계이며 현재 구현 완료 주장과 구분한다.')
note('어휘 사전은 영상 수에 비례해 자동 증가시키기보다 행동·객체·상태·별칭을 분리하고 새 표현을 미확정 후보로 모은 뒤 검토·버전 관리한다. 높은 일치 F1이나 GEBD 경계만으로 새로운 요리 행동 라벨의 정확성을 보장할 수 없다.')

page('14  다음 벤치마크: 단계 누락을 직접 측정')
table(['축','실험 계획','보고할 지표'],[['정답','전체 영상에서 독립 2인 주석: 모든 짧은 투입·필수 단계·객체 상태, 가려짐·불확실성 포함','주석자 일치, 종류별 표본 수, 장면·주방·메뉴 단위 holdout'],['S1 경계','인접 gray/HS+V, HSV/CLIP/DINO two-window, fusion, RBF PELT, TW-FINCH, uniform; 동일 후보 예산과 동일 선택 프레임 예산을 각각 평가','±1/2/5초 P/R/F1, 상대 .05 별도, 짧은 사건 recall, 후보→관측 커버리지'],['S3 비용·입력','같은 1080p 프레임, 1080/720/480/360 개별·4·9장, 모든 합성 장면 정렬; 독립 반복 확대','실측 input/docs/reports/cached, 유효 응답율, p50/p95, 유효 출력당 비용'],['AR / TAS 의미','고정 어휘 + 객체·상태 라벨, 행동 존재와 시간 구간을 분리; 사람이 확인한 정답 대비 평가','종류별 macro recall, 필수 단계 누락률, segmental F1@10/25/50, 순서 edit'],['누락 원인','원본에서도 안 보임 / S1 미선택 / 입력 축소 손실 / 의미 분류 오류 / 연속 단계 합침 / 후처리 삭제를 분리','단계별 누락 수와 복구율, 재관측 추가 비용'],['운영 조건','오프라인과 인과적 온라인을 별도로 평가; 미래 창 지연과 후보 확정 규칙을 명시','경계 지연, 처리 속도, 전체 토큰 예산, GPU 비용']],[120,405,231])
para('높은 F1에도 단계가 사라질 수 있다: 긴 젓기 구간이 평균 점수를 지배하거나, 시작·끝을 하나로 합치거나, 정답 자체가 큰 단계만 정의하거나, 선별되지 않은 짧은 사건이 평가에서 빠지기 때문이다. 필수 단계 하나를 놓쳤는지 직접 세는 지표를 주 지표에 추가해야 한다.')
para('통계: 영상 단위 bootstrap 신뢰구간을 보고하고, 테스트 영상에서 창 크기·gamma·quota를 다시 고르지 않는다. 2회 반복 및 1영상의 작은 차이는 우승 주장에 사용하지 않는다. 선별 밖 구간의 독립 무작위·밀집 감사를 포함한다.')
note('이 페이지는 실험 제안이며 수행 결과가 아니다. 논문 전수 조사 및 AR/TAS 모델 학습은 이번 두 PDF 통합 작업에 포함하지 않았다. 확인되지 않은 누락 단계를 계획 지식으로 추론한 경우 관측 사건과 별도 저장해야 한다.')

page('15  재현성·파일 목록·빠진 증거')
para('출처 표기: A = charts-ko.pdf 6페이지, B = S1_앞뒤구간비교_실험보고.pdf 11페이지. 둘 다 sources/에 원본 사본과 SHA-256을 보존했다. 보고서 표의 CSV에는 원본 소수 정밀도 또는 표시 정밀도를 유지했다.')
para('A/B는 제공된 문서의 보고 수치를 전사했다. 각 방법 원시 예측·하이퍼파라미터·전체 GT를 전달받지 못했으므로 독립 재평가가 아니다. B에서 언급된 원시 실험 폴더는 현재 체크아웃에 없다. A의 곡선은 정확한 좌표를 임의 추정하지 않았다.')
para('저장소 근거는 manifest.json에 경로·해시를 남기고 repository_evidence/에 JSON 사본을 보존했다. 최신 1080p 표는 엄격한 장면/evidence 감사 이후 summary를 사용했다. 참고 raw JSON에는 상세 반복·영수증·하위 density·후보 예산 조건이 있다.')
table(['동봉 파일군','내용'],[['benchmark_report.pdf','이 보고서'],['A_*.csv','GEBD 17방법, 요리 13방법, 후보 P/R, 280/560 cap'],['B_*.csv','two-window 11방법과 ablation'],['C_*.csv','ROI 13방법, 배분 17변형, 특징 9방법, 전처리 6backend'],['D_*.csv','1080p 11조건, 기존 합성, 장면 정렬'],['E_*.csv','불고기 통합 파이프라인'],['manifest.json / repository_evidence / sources','출처 해시, 원시 결과 사본, 제공 PDF 원본']],[270,486])
note('최종 판단: S1에서는 앞뒤 구간 비교, S3에서는 480p 개별/장면별 9장 합성을 다음 검증 대상으로 삼을 근거가 있다. 그러나 전체 단계의 의미 보존, 신규 주방 일반화, 온라인 성능은 아직 검증되지 않았다. 서로 다른 표본의 프레임 절감률과 이미지 토큰 절약률을 곱해 종단 비용 절감으로 주장하지 않는다.')

evidence=['hs_v_ablation/summary.json','pan_full_hsv/summary.json','fc06_budget_diagnosis/summary.json','feature_statistics/summary.json','preprocessing_benchmark/summary.json','gpu_resident_diff/summary.json','fixed_camera_pilot/summary.json','youtube_smoke/summary.json','bulgogi_continuous/summary.json','bulgogi_luna/analysis.json','single_video_review_loop_fc06_session_luna/summary.json','lfs_transition_windows_20261012/final_audit.json','1080p_packing_20261013/verification.json','1080p_packing_20261013/protocol.json','1080p_packing_20261013/dataset.json']
for rel in evidence:
 if (ROOT/'experiments'/rel).exists():read('experiments/'+rel)
for s in list(sources):
 if s['path'].startswith('experiments/'):
  dest=OUT/'repository_evidence'/s['path'].removeprefix('experiments/');dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(ROOT/s['path'],dest)
(OUT/'manifest.json').write_text(json.dumps({'report_date':'2026-10-13','authoring':'synthesis only, no new model calls','sources':sources,'tables':exports},ensure_ascii=False,indent=2),encoding='utf-8')
def footer(c,doc):
 c.setStrokeColor(TEAL);c.setLineWidth(.6);c.line(42,37,798,37)
 c.setFont('Ko',8);c.setFillColor(BLUE);c.drawString(42,24,'Robotable | 방법론 통합 벤치마크 | 2026-10-13');c.drawRightString(798,24,str(doc.page))
doc=SimpleDocTemplate(str(OUT/'benchmark_report.pdf'),pagesize=(840,594),leftMargin=42,rightMargin=42,topMargin=35,bottomMargin=49,title='영상 분석 방법론 통합 벤치마크',author='Robotable research synthesis')
doc.build(story,onFirstPage=footer,onLaterPages=footer)
print(OUT/'benchmark_report.pdf')
