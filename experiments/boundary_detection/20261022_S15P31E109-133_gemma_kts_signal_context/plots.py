"""Actual signal plots, complete six-video gallery and experiment report."""
import argparse
import pathlib
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.patches import FancyBboxPatch
import core_snapshot as c
from gallery import write_gallery

HERE=pathlib.Path(__file__).resolve().parent
NAMES={'tcn_base':'Gemma TCN 단독','kts_curve':'KTS 곡선 비학습','kts_dp':'KTS 전역 분할',
       'tcn_context':'TCN 곡선 문맥 학습','kts_context':'KTS 곡선 문맥 학습',
       'fusion_point':'TCN+KTS 같은 시점 결합','fusion_context':'TCN+KTS 주변 곡선 학습'}


def font():
    path=HERE/'fonts/Pretendard-Regular.ttf';font_manager.fontManager.addfont(str(path))
    plt.rcParams.update({'font.family':font_manager.FontProperties(fname=path).get_name(),'axes.unicode_minus':False,
                         'font.size':11,'svg.fonttype':'path','figure.facecolor':'#f8fafc','axes.facecolor':'white'})


def pipeline(out):
    fig,ax=plt.subplots(figsize=(16,5));ax.set(xlim=(0,16),ylim=(0,5));ax.axis('off')
    boxes=[(0.3,1.8,2.3,1.4,'영상 → 고정 Gemma\n1 FPS · 768차원\n기존 캐시 재사용'),
           (3.3,3,3,1.2,'1차 TCN\nL2 임베딩+직전 차이\n경계 확률 곡선 1개'),
           (3.3,.6,3,1.6,'KTS · 비학습\n2·4·8초 분할 이득\n전역 분할 반복도 + 특징 변화\n곡선 5개'),
           (7.3,1.7,3.5,1.6,'시간 × 신호 채널 = T × 6\n1×1 → 잔차 Conv1D 3층\nkernel 3 · dilation 1/2/4\n앞뒤 7초의 곡선 패턴 학습'),
           (11.9,1.8,3.5,1.4,'1×1 → sigmoid\n검증에서 선택한 임계값\n2초 NMS → 전환 시각')]
    for x,y,w,h,label in boxes:
        ax.add_patch(FancyBboxPatch((x,y),w,h,boxstyle='round,pad=.07',facecolor='#e0f2fe',edgecolor='#0284c7'))
        ax.text(x+w/2,y+h/2,label,ha='center',va='center')
    for a,b in [((2.7,2.8),(3.2,3.5)),((2.7,2.2),(3.2,1.5)),((6.4,3.5),(7.2,2.9)),((6.4,1.4),(7.2,2.1)),((10.9,2.5),(11.8,2.5))]:
        ax.annotate('',xy=b,xytext=a,arrowprops=dict(arrowstyle='->',lw=2,color='#334155'))
    ax.text(8,4.65,'Gemma → TCN·KTS 신호의 주변 움직임 학습',ha='center',fontsize=20)
    ax.text(8,.1,'결합 훈련용 TCN 곡선은 해당 원본 그룹을 제외한 OOF 예측 · 그림 픽셀 대신 곡선 수치 학습',ha='center',fontsize=12)
    fig.savefig(out/'pipeline.png',dpi=160,bbox_inches='tight');fig.savefig(out/'pipeline.svg',bbox_inches='tight');plt.close(fig)


def plot_video(out,item,curves,scores,freeze,predictions,window=None,suffix=''):
    vid=item['id'];t=curves['times__'+vid];ks=curves['kts__'+vid];base=curves['tcn__'+vid]
    fig,axes=plt.subplots(3,1,figsize=(16,8),sharex=True,layout='constrained')
    axes[0].plot(t,base,color='#2563eb',label='1차 TCN 경계 확률');axes[0].set(ylabel='TCN 확률',ylim=(-.04,1.04))
    for j,w in enumerate([2,4,8]):
        gain=ks[:,j];axes[1].plot(t,gain/(np.percentile(gain,95)+1e-8),alpha=.8,label=f'{w}초 분할 이득 / P95')
    axes[1].plot(t,ks[:,3],color='#111827',lw=1.2,label='KTS 전역 분할 반복도');axes[1].set(ylabel='KTS 곡선',ylim=(-.04,2.5))
    for arm,color in [('fusion_context','#dc2626'),('fusion_point','#a855f7'),('tcn_context','#0d9488')]:
        axes[2].plot(t,scores[arm+'__'+vid],color=color,alpha=.9,label=NAMES[arm])
    events=next(p['times'] for p in predictions if p['id']==vid and p['method']=='fusion_context' and p['policy']=='threshold' and p['tolerance']==1)
    for event in events:axes[2].plot([event],[1.02],marker='v',color='#dc2626',ms=5)
    axes[2].axhline(freeze['thresholds']['fusion_context'],color='#dc2626',ls=':',lw=1,label='결합 검증 임계값')
    axes[2].set(ylabel='2차 경계 확률',xlabel='영상 시각 (초)',ylim=(-.04,1.08))
    for ax in axes:
        for b in item['boundaries']:ax.axvline(b,color='#16a34a',alpha=.55,lw=.9,ls='--')
        ax.grid(alpha=.15);ax.legend(loc='upper right',fontsize=9,ncol=2)
        ax.set_xlim(*(window if window else (0,item['duration_s'])))
    fig.suptitle(f'{vid} · 실제 개발 테스트 곡선'+(' · 확대' if window else '')+'\n초록 점선: 개인 reviewed:true 참조 경계 · 빨간 삼각형: 결합 검출',fontsize=15)
    name=vid+suffix
    fig.savefig(out/(name+'.png'),dpi=140);fig.savefig(out/(name+'.svg'));plt.close(fig)
    return name


def report(run):
    font();out=run/'figures';out.mkdir(exist_ok=False)
    protocol=c.read(run/'protocol.json');cfg=protocol['config'];freeze=c.read(run/'selection_freeze.json')
    manifest=c.read(run/'split_manifest.json');vals=c.read(run/'validation_results.json');tests=c.read(run/'test_results.json')
    done=c.read(run/'completion.json');predictions=c.read(run/'test_predictions.json')
    curves=np.load(run/'signal_curves.npz');scores=np.load(run/'test_scores.npz')
    pipeline(out);gallery=[]
    for i in manifest['test']:
        gallery.append(plot_video(out,i,curves,scores,freeze,predictions))
        # Deterministic illustration: first reference boundary, no cherry-picked success.
        center=i['boundaries'][0] if i['boundaries'] else i['duration_s']/2
        gallery.append(plot_video(out,i,curves,scores,freeze,predictions,(max(0,center-15),min(i['duration_s'],center+15)),'_first_boundary'))
    lines=['# Gemma·TCN·KTS 신호 곡선 문맥 학습 — 실제 실험 결과','',
           '[S15P31E109-133](https://ssafy.atlassian.net/browse/S15P31E109-133) · 로컬 미커밋·미공유 산출물.','',
           '![파이프라인](figures/pipeline.png)','',
           '그림을 이미지로 분류하지 않고 시간별 곡선 수치를 학습했다. 고정 Gemma 768차원 → 1차 TCN 경계확률 1채널 + KTS 관련 5채널 → 2차 비인과 TCN → 전환 확률 → 임계값/2초 NMS.','',
           '## 데이터와 누수 방지','',
           '- 기존 개인별 reviewed:true 32편/451구간/419경계. TRAIN22/검증4/개발테스트6, source group14/4/4가 비중첩이다. AI50 미검수 라벨은 사용하지 않았다.',
           '- 기존6편 테스트는 여러 연구에서 노출된 개발 자료다. 이번 선택에서는 제외했으나 새로운 독립 최종 일반화 성능이 아니다.',
           '- TRAIN14그룹을 4fold로 나누고 해당 그룹을 제외해 학습한 두 seed TCN 평균을 결합 학습에 사용했다. base 체크포인트는400업데이트 고정이며 OOF 제외그룹 라벨로 선택하지 않았다.',
           '- 검증/테스트의1차 TCN은 TRAIN22만으로 학습한 두 seed 평균이다. 결합 체크포인트는 검증 weighted BCE, 임계값은 검증 F1±1초로 선택했다. 테스트 추론 전 selection_freeze.json에 모두 고정했다.',
           '- KTS 선형 커널 산포 = ΣKii − ΣKij/n. 전역 DP는 최소3표본 구간으로2/4/8후보·분 예산을 각각 최적화한다. 이 경계들의1초 가우시안 반복도와2/4/8초 국소 분할 이득, 인접 임베딩 cosine 변화가5채널이다.',
           '- KTS 국소 분할 이득은 같은 커널 산포의 분할 전후 차이다. 독립적인 전역 KTS 확률이라는 뜻은 아니다. KTS 자체는 학습하지 않고 결합부 가중치를 학습한다.',
           '- 결합6→32 1×1, 잔차kernel3 dilation1/2/4,32→1 1×1과sigmoid. 입력 곡선 기준±7초이며1차TCN 자체도±7초다. 전역KTS는 영상 전체를 보므로 스트리밍 인과 모델이 아니다.',
           '- TRAIN 유효표본만 정규화/양성가중치 계산. 소규모2seed,400updates/모델의 탐색 실험이며 기존116의5seed/검증선택 base와 직접 동일조건 순위를 만들지 않는다.','',
           '## 검증 선택 임계값 + NMS: 주평가 ±1초','',
           '| 방법 | 검증 F1 | 임계값 | 개발테스트 P | R | F1 | TP/FP/FN |','|---|---:|---:|---:|---:|---:|---|']
    for r in [r for r in tests if r['policy']=='threshold' and r['tolerance']==1]:
        v=next(v for v in vals if v['method']==r['method'] and v['policy']=='threshold' and v['tolerance']==1)
        lines.append(f"| {NAMES[r['method']]} | {100*v['f1']:.2f}% | {freeze['thresholds'][r['method']]:.2f} | {100*r['precision']:.2f}% | {100*r['recall']:.2f}% | {100*r['f1']:.2f}% | {r['tp']}/{r['fp']}/{r['fn']} |")
    lines+=['',f"검증 기준 전체 선택: **{NAMES[freeze['selected_method']]}**. 추가 학습모델 중 검증 선택: **{NAMES[freeze['selected_learned']]}**. 개발테스트 결과로 선택을 바꾸지 않았다.",'',
            '## 고정4후보/분: 별도 평가','', '| 방법 | 검증 F1 ±1초 | 개발테스트 F1 ±1초 | 개발테스트 F1 ±3초 |','|---|---:|---:|---:|']
    for r in [r for r in tests if r['policy']=='fixed4' and r['tolerance']==1]:
        v=next(v for v in vals if v['method']==r['method'] and v['policy']=='fixed4' and v['tolerance']==1)
        t=next(v for v in tests if v['method']==r['method'] and v['policy']=='fixed4' and v['tolerance']==3)
        lines.append(f"| {NAMES[r['method']]} | {100*v['f1']:.2f}% | {100*r['f1']:.2f}% | {100*t['f1']:.2f}% |")
    fusion=next(r for r in tests if r['method']=='fusion_context' and r['policy']=='threshold' and r['tolerance']==1)
    base=next(r for r in tests if r['method']=='tcn_base' and r['policy']=='threshold' and r['tolerance']==1)
    point=next(r for r in tests if r['method']=='fusion_point' and r['policy']=='threshold' and r['tolerance']==1)
    lines+=['','## 판단과 한계','',
            f"주변 곡선 결합의 개발테스트 F1은 {100*fusion['f1']:.2f}%, 1차TCN {100*base['f1']:.2f}%, 같은시점결합 {100*point['f1']:.2f}%다. 이 비교는 위 검증선택 임계값 정책에만 해당한다. 향상 여부는 재현·검수된 범위에서 해석하고 후보예산 정책과 혼합하지 않는다.",
            '특정 원본과 촬영자에 대한 과적합, OOF의 적은 base 학습량과 전체 TRAIN base 간 분포 차이, 검증4편 선택 변동,1FPS 경계 양자화가 남는다. 사람 라벨도 개인 기준이며 회사 기준 일치나 팀합의를 검증한 것은 아니다.',
            '원본 프레임의 작은 재료·행동을 새로 판독하거나 Gemma를 미세조정하지 않았다. 곡선 패턴만으로 의미가 다른 경계를 완전히 구별할 수 있다는 증거는 아니다. 최종 채택은 보류하며 추가 독립 자료에서 확인해야 한다.','',
            '## 실제 실행·산출물','',
            f"- 신규 모델 {done['new_models']}개, 총 {done['updates']}updates. fit/validation 합계 {done['fit_seconds']:.3f}초. TRAIN/검증 KTS {done['train_validation_kts_seconds']:.3f}초. 데이터 로딩을 포함한 runner 경과 {done['elapsed_seconds']:.3f}초. 영상디코딩·Gemma인코더 비용은 포함하지 않았다.",
            '- 새 API 호출0, 새 인코더 추론0, 다운로드0. 고정 기존 Gemma 캐시 재사용. 실행/평가 소스 SHA와 스냅샷은 protocol.json/source/, 영상 OID·라벨해시·캐시 메타는 protocol.json에 있다.',
            '- [전체6편 곡선 갤러리](gallery.html): 전체 영상 + 첫 참조 경계 주변을 모두 동일 규칙으로 표시. 성공 사례만 고르지 않았다.',
            '- signal_curves.npz: 시간/TCN/KTS 수치. test_scores.npz: 각 방법의 확률. test_predictions.json: 영상별 검출과 일대일 매칭 집계. kts_cuts.json: 각 예산의 KTS 전역분할.',
            '- base_oof/:8개 OOF모델, base_full/:2개 배포base, meta/:8개 결합/절제모델. OOF를 배포에 사용하지 않는다.',
            '- 라벨 없는 추론: predict.py --run <이 run 경로> --features <동일 스키마 Gemma NPZ> --duration <영상초> --output <새 JSON>. 새 영상의 Gemma 추출은 포함하지 않는다.',
            '- 검증: verification.json, tests.log. 원본·캐시·라벨·reviewed플래그를 수정하지 않는다. Git push/merge·외부 배포는 실행하지 않았다.','']
    (run/'report.md').write_text('\n'.join(lines),encoding='utf-8')
    write_gallery(run, gallery)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--run',required=True);a=p.parse_args();report(HERE/'runs'/a.run)
