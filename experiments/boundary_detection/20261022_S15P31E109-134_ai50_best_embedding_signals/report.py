"""Render every outer evaluation clip's real curves and summarize sealed results."""
import argparse,html,pathlib
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.patches import FancyBboxPatch
import temporal as c
import pipeline as p
H=pathlib.Path(__file__).resolve().parent
NAMES={'gemma_tcn':'Gemma TCN 단독','ai50_difference':'AI50 차분 TCN','kts_curve':'Gemma KTS 비학습 곡선',
 'gemma_context':'Gemma 확률 곡선 문맥','fusion6_context':'Gemma+KTS 6채널 문맥',
 'fusion7_point':'Gemma+KTS+AI50 7채널 같은 시점','fusion7_context':'Gemma+KTS+AI50 7채널 문맥'}


def setup():
 path=H/'fonts/Pretendard-Regular.ttf';font_manager.fontManager.addfont(str(path))
 plt.rcParams.update({'font.family':font_manager.FontProperties(fname=path).get_name(),'font.size':11,'axes.unicode_minus':False,'svg.fonttype':'path','figure.facecolor':'#f8fafc'})


def diagram(figures):
 fig,ax=plt.subplots(figsize=(16,6));ax.axis('off');ax.set(xlim=(0,16),ylim=(0,6))
 boxes=[(.2,2.2,2.5,1.8,'AI50 영상만\n50원본 · 65클립\n실제 PTS · 1 Hz\n미검수 AI 참조'),
  (3.4,4,3.1,1.2,'고정 Gemma 임베딩\n전체 프레임 · 768차원\nL2+직전 차이 → 1536채널\nTCN → 확률 1개'),
  (3.4,2.3,3.1,1.2,'같은 Gemma 임베딩\nKTS → 변화 곡선 5개'),
  (3.4,.5,3.1,1.2,'지역 차분 45차원\nAI50 차분 TCN\n경계 확률 1개'),
  (7.7,2,3.2,2,'시간 × 7개 곡선\n1×1: 7 → 32\n잔차 Conv1D 3층\nkernel3 · dilation1/2/4\n입력 곡선의 ±7초'),
  (12,2.1,3.5,1.8,'1×1: 32 → 1\nsigmoid → 전환 확률\n검증 선택 임계값\n2초 NMS → 경계')]
 for x,y,w,h,t in boxes:
  ax.add_patch(FancyBboxPatch((x,y),w,h,boxstyle='round,pad=.08',edgecolor='#0284c7',facecolor='#e0f2fe'))
  ax.text(x+w/2,y+h/2,t,ha='center',va='center')
 for a,b in [((2.8,3.7),(3.3,4.5)),((2.8,3),(3.3,2.9)),((2.8,2.4),(3.3,1.1)),((6.6,4.5),(7.6,3.5)),((6.6,2.9),(7.6,3)),((6.6,1.1),(7.6,2.5)),((11,3),(11.9,3))]:ax.annotate('',xy=b,xytext=a,arrowprops={'arrowstyle':'->','lw':2,'color':'#334155'})
 ax.text(8,5.7,'AI50 전용 · Gemma / KTS / 차분 TCN 신호 결합',ha='center',fontsize=21)
 ax.text(8,.05,'원본 OID를 제외한 crossfit 점수로 결합 학습 · 외부 분할 30/16/4 유지 · 과거 32편 입력 사용 0',ha='center',fontsize=12)
 fig.savefig(figures/'pipeline.png',dpi=160,bbox_inches='tight');fig.savefig(figures/'pipeline.svg',bbox_inches='tight');plt.close(fig)


def curve(figures,i,bases,ks,scores,reports,freeze,zoom=False):
 cid=i['id'];t=i['times'];k=ks[cid]
 fig,axes=plt.subplots(4,1,figsize=(16,10),sharex=True,layout='constrained')
 axes[0].plot(t,bases['gemma__'+cid],color='#2563eb',label='Gemma TCN');axes[0].set(ylabel='Gemma 확률',ylim=(-.03,1.03))
 displayed=[]
 for j,w in enumerate([2,4,8]):
  normalized=k[:,j]/(np.percentile(k[:,j],95)+1e-8);displayed.append(normalized)
  axes[1].plot(t,normalized,alpha=.8,label=f'전후 각 {w}초 분할 이득 / P95')
 axes[1].plot(t,k[:,3],color='#111827',label='KTS 전역 분할 반복도')
 axes[1].set(ylabel='KTS 곡선',ylim=(-.03,max(1.1,1.05*max(float(v.max()) for v in displayed))))
 axes[2].plot(t,bases['difference__'+cid],color='#f97316',label='AI50 차분 TCN');axes[2].set(ylabel='AI50 확률',ylim=(-.03,1.03))
 for m,color in [('fusion7_context','#dc2626'),('fusion7_point','#a855f7'),('fusion6_context','#0d9488')]:axes[3].plot(t,scores[m+'__'+cid],label=NAMES[m],color=color,alpha=.85)
 row=next(r for r in reports['fusion7_context']['per_clip'] if r['id']==cid)
 for event in row['predictions_s']:axes[3].plot(event,1.02,'v',color='#dc2626',ms=5)
 axes[3].axhline(freeze['thresholds']['fusion7_context'],color='#dc2626',ls=':',label='7채널 문맥 검증 임계값')
 axes[3].set(ylabel='결합 확률',xlabel='실제 영상 시각 (초)',ylim=(-.03,1.08))
 center=i['bounds'][0] if len(i['bounds']) else i['duration_s']/2
 limits=(max(0,center-15),min(i['duration_s'],center+15)) if zoom else (0,i['duration_s'])
 for ax in axes:
  for b in i['bounds']:ax.axvline(b,color='#16a34a',ls='--',alpha=.65,lw=.9)
  for a,b in i['meta']['unknown_intervals_closed_s']:ax.axvspan(a,b,color='#64748b',alpha=.16)
  ax.set_xlim(*limits);ax.grid(alpha=.15);ax.legend(loc='upper right',ncol=2,fontsize=9)
 fig.suptitle(f"{i['meta']['split']} · {cid[:12]} · 미검수 AI 참조\n초록 점선: 평가 대상 AI 경계 · 회색: 닫힌 불확실 구간 · 빨간 삼각형: 7채널 문맥 검출",fontsize=15)
 name=i['meta']['split']+'_'+cid[:12]+('_first_boundary' if zoom else '')
 fig.savefig(figures/(name+'.png'),dpi=130);fig.savefig(figures/(name+'.svg'));plt.close(fig);return name


def main():
 parser=argparse.ArgumentParser();parser.add_argument('--run',required=True);a=parser.parse_args();out=H/'runs'/a.run
 setup();figures=out/'figures';figures.mkdir(exist_ok=False)
 cfg=c.read(H/'config.yaml');split,_,ds=p.load_data(cfg);val=c.read(out/'validation_results.json');test=c.read(out/'test_results.json');freeze=c.read(out/'selection_freeze.json');done=c.read(out/'completion.json')
 bases=np.load(out/'base_curves.npz');ks=np.load(out/'kts_curves.npz');diagram(figures);gallery=[]
 for s in ['test','validation']:
  scores=np.load(out/(s+'_scores.npz'));reports=test if s=='test' else val
  for i in split[s]:
   gallery.append(curve(figures,i,bases,ks,scores,reports,freeze))
   if s=='test':gallery.append(curve(figures,i,bases,ks,scores,reports,freeze,True))
 lines=['# AI50 전용 Gemma·TCN·KTS·차분 신호 결합 결과','',
  '[S15P31E109-134](https://ssafy.atlassian.net/browse/S15P31E109-134) · 로컬 미커밋·미공유. 방법 채택은 결과와 별도 판단한다.','',
  '![파이프라인](figures/pipeline.png)','',
  '## 질문과 입력','',
  '기존 사람 검수 32편을 제외하고 미검수 AI50만 학습·검증·개발 테스트에 사용했다. 같은 영상에서 새로 추출한 Gemma 특징으로 TCN·KTS 신호를 만들고, AI50 차분 TCN 확률을 추가해 주변 곡선 패턴을 학습했다. 시간별 숫자 곡선을 채널로 입력하며, 그래프 이미지를 분류하거나 그래프 신경망을 학습하는 방식은 아니다.',
  '입력은 고정된 50원본·65클립·354.18분이다. 분할은 훈련 30원본·45클립, 검증 16원본·16클립, 개발 테스트 4원본·4클립이다. 모든 2,241개 AI 구간의 reviewed:false를 보존한다. 불확실 구간의 양끝을 포함하는 마스크, 계산 창 이음새·클립 양끝의 제외, 실제 소수점 PTS는 실험128 규격을 그대로 사용한다. 학습 타깃도 반경 1초 삼각형이다. 결과는 AI 참조와의 일치도이며 사람 정답 정확도나 회사 라벨과의 일치도가 아니다.','',
  '## Git에서 고른 임베딩','',
  'Git 커밋 652095c5f6d73b644e8b3c0dd8daacc33c645292의 ranking.csv를 감사했다. 동일 4후보/분 경계 평가에서 Gemma KTS의 F1±5초는 57.76%, CLIP KTS는 52.23%였다. ±3초는 각각 53.41%, 44.31%다. DINO의 별도 54.3%는 선택 프레임의 경계 관측률 A이므로 직접 순위화하지 않았다. 이번 경계 검출 질문에 맞는 비교에서 상위 인코더를 골랐으며, 모든 조건에서 최고라는 뜻은 아니다.',
  '선택 인코더는 google/embeddinggemma-2, revision 914f7f89142e33e77833254d9c9b90c3cef7303b다. 원본 해상도의 전체 프레임, 이미지 토큰 상한 280개, 출력 768차원을 사용한다. 이 PC에 원래 Robotable 래퍼가 없어 공식 SentenceTransformer 구현을 사용했다. GPU 시간을 줄이기 위해 공식 권장 BF16으로 계산하고 FP32 배열로 저장했다. 엄격한 FP32 계산의 실제 16프레임과 비교해 최소 코사인 유사도 0.9998438, 최대 절대 차이 0.003299를 사전 확인했다. 과거 FP32 방법을 비트 단위로 재현했거나 정밀도 효과를 분리한 비교는 아니다. [공식 모델 카드](https://huggingface.co/google/embeddinggemma-2/blob/914f7f89142e33e77833254d9c9b90c3cef7303b/README.md).','',
  '## 학습과 분할','',
  '- 원본·수집 그룹이 겹치지 않는 외부 30/16/4 분할은 보존했다. 훈련 자료의 수집 그룹은 하나라 엄격한 수집 그룹 OOF는 불가능하다. 이번에는 원본 OID 기준 4fold crossfit을 사용하며, 한 원본의 모든 편집 클립을 함께 제외한다. 같은 수집 그룹의 상관은 남는다.',
  '- 결합 훈련에 쓰는 Gemma TCN과 차분 TCN 확률은 해당 훈련 원본을 제외한 모델로 만들었다. 실험128 모델이 자기 훈련 자료에 낸 확률을 그대로 결합 학습에 넣지 않는다. 검증·개발 테스트에 사용할 차분 분기는 전체 TRAIN으로 새로 학습하며, 실험128과 같은 입력·구조·Adam·400업데이트를 사용한다.',
  '- 1차 Gemma TCN 입력은 L2 정규화한 768차원 e_t와 직전 표본과의 절대 차이 |e_t−e_(t−1)|를 연결한 1536채널이다. 클립 첫 표본의 차이는 0이다. 훈련 유효 표본에서만 평균·표준편차와 양성 가중치를 계산한다. 차분 TCN은 기존 45차원 지역 차분과 관측 유효 채널을 입력하며, 정규화는 원래 실험128의 TRAIN 관측 규칙을 따른다.',
  '- 6채널은 Gemma TCN 확률, KTS 국소 전후 각 2·4·8초의 분할 이득, 전역 2·4·8후보/분 예산의 분할 반복도, 인접 Gemma 특징 변화다. 7채널은 여기에 AI50 차분 TCN 확률을 추가한다. 국소 이득은 KTS와 같은 선형 커널 산포의 분할 전후 차이며 전체 창 길이는 각각 4·8·16초다. 전역 KTS는 영상 전체를 보므로 스트리밍 인과 모델이 아니다.',
  '- 결합 TCN은 1×1 입력 투영 → 잔차 Conv1D 3층(kernel 3, dilation 1/2/4) → 1×1 → sigmoid다. 입력 곡선 기준 앞뒤 7초를 보며, 1차 TCN 자체의 문맥도 추가로 겹친다. 같은 시점 결합 비교에서는 시간 Conv층을 제거한다.',
  '- 1차 TCN은 400업데이트의 최종 가중치로 고정한다. 결합 체크포인트는 검증 BCE로 선택하고, 임계값은 검증 micro F1±1초 최대 → 오탐 최소 → 임계값 최대 순으로 선택한다. 코드·가중치·선택을 selection_freeze.json에 고정한 뒤 개발 테스트의 경계 모델을 추론했다. 고정 인코더의 라벨 없는 특징 추출은 선택 전에 수행한다.',
  '- 과거 최종 4원본은 실험128에서 이미 결과가 노출돼 이번에는 개발 확인 자료다. 이번 결과를 본 뒤 방법·임계값·가중치를 바꾸지 않았다. 유효 손실 표본이 없는 훈련 4클립은 업데이트 추출에서 제외하며, 원본과 마스크는 보존했다.','',
  '## 결과 — 검증 선택 임계값 + 2초 NMS','',
  '| 방법 | 검증 F1 ±1초 | 임계값 | 개발 P | 개발 R | 개발 F1 ±1초 | 개발 F1 ±3초 | 개발 TP/FP/FN |',
  '|---|---:|---:|---:|---:|---:|---:|---|']
 for name in val:
  v=val[name]['micro']['1'];t=test[name]['micro']['1'];t3=test[name]['micro']['3']
  lines.append(f"| {NAMES[name]} | {100*v['f1']:.2f}% | {freeze['thresholds'][name]:.2f} | {100*t['precision']:.2f}% | {100*t['recall']:.2f}% | {100*t['f1']:.2f}% | {100*t3['f1']:.2f}% | {t['tp']}/{t['fp']}/{t['fn']} |")
 lines+=['',f"검증 선택: **{NAMES[freeze['selected_method']]}**.",'',
  '위 표는 이번 공통 분할·마스크·임계값 0.05~0.95 탐색의 비교다. 실험128은 임계값 0.1~0.9와 MobileNet 특징을 사용했으므로 새 실행 전체와 동일한 조건은 아니다. 차분 분기의 가중치 재현 오차는 verification.json에 별도로 기록한다.','',
  '## 실제 시간과 파일','',
  f"신규 모델 {done['new_models']}개, 총 {done['updates']}업데이트를 실행했다. 학습·검증 합계는 {done['fit_seconds']:.3f}초, 학습·평가 실행 전체는 {done['elapsed_s']:.3f}초다. Gemma 추출과 영상 디코딩 시간은 features/manifest.json의 클립별 wall/encoder 시간으로 따로 확인한다. 실험128의 특징 준비를 제외한 0.174초 추론과 종단간 비용을 직접 비교하지 않는다.",
  '[실제 전체 그래프 갤러리](gallery.html)에는 개발 테스트 4편 전체와 첫 AI 경계 확대, 검증 16편 전체를 표시했다. 회색 영역은 평가에서 제외한 불확실 구간이다.',
  'protocol.json/source/는 설정·코드 SHA·입력 OID와 해시, oof_audit.json은 원본 crossfit 목록, selection_freeze.json은 선택 고정 기록이다. test_results.json에 원본별 예측·일대일 매칭·오탐·누락이 있다. base_curves.npz와 kts_curves.npz는 전체 65편의 숫자 곡선, meta/는 결합 가중치다. 실제 검증 상태는 verification.json에서 확인한다.',
  '새 생성형 모델·유료 API 호출은 0회다. 인코더 가중치 다운로드와 새 Gemma 로컬 추론은 실행했다. 기존 32편의 데이터·학습 가중치는 사용하지 않았고, 원본·라벨·검수 플래그를 수정하지 않았다. Git push·merge·외부 배포도 실행하지 않았다.','',
  '## 한계와 판단','',
  '이번은 미검수 AI 경계 재현 실험이며, 개발 테스트는 이미 노출된 4원본으로 작다. 원본 crossfit은 수집 그룹의 상관을 제거하지 않고, OOF와 전체 TRAIN 모델의 학습량도 다르다. 인코더 계산 정밀도와 공식 래퍼로의 변경도 있다. 점수 상승만으로 실제 조리 단계 인식, 회사 라벨 일치, 독립 일반화 성공을 주장할 수 없다. 방법 채택은 별도 독립 자료와 라벨 검수로 확인해야 한다.']
 (out/'report.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
 cards=''.join(f'<section><h2>{html.escape(n)}</h2><img src="figures/{n}.svg" loading="lazy"></section>' for n in gallery)
 page='<!doctype html><html lang="ko"><meta charset="utf-8"><title>AI50 Gemma·KTS·TCN 곡선</title><style>@font-face{font-family:Pretendard;src:url(../../fonts/Pretendard-Regular.ttf)}body{font-family:Pretendard,sans-serif;margin:28px;background:#f8fafc;color:#0f172a}section{padding:16px;margin:24px 0;background:white;border:1px solid #cbd5e1;border-radius:12px}img{width:100%;height:auto}h2{font-size:18px}</style><h1>AI50 전용 실제 신호 곡선</h1><p>미검수 AI 참조 · 과거 32편 입력 사용 0 · 개발테스트4편+검증16편 전부 · 회색은 제외영역</p><section><img src="figures/pipeline.svg"></section>'+cards+'</html>'
 (out/'gallery.html').write_text(page,encoding='utf-8');c.dump(out/'graph_manifest.json',dict(figures=gallery,count=len(gallery),font='Pretendard',all_outer_evaluation_clips=True))
 print('Report and',len(gallery),'graphs rendered')


if __name__=='__main__':main()
