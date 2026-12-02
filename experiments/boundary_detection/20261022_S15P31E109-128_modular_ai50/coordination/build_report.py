"""Derive report/plots from frozen results only. No training or model selection."""
import json
from pathlib import Path
import shutil

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager
import numpy as np

HERE=Path(__file__).resolve().parent
BASE=HERE.parent
REPO=BASE.parents[2]
RUN=BASE/'runs/ai50_fixed400_v1'


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def main():
    fonts=HERE/'fonts'
    fonts.mkdir(exist_ok=True)
    source=REPO.parent/'local-data/handoff-restore-check-20261021/review-output/report-system-five-20261019/fonts'
    for name in ['Pretendard-Regular.ttf','Pretendard-LICENSE.txt']:
        target=fonts/name
        if not target.exists():
            shutil.copyfile(source/name,target)
    font_manager.fontManager.addfont(str(fonts/'Pretendard-Regular.ttf'))
    plt.rcParams.update({'font.family':'Pretendard','axes.unicode_minus':False,'font.size':11,
                         'axes.spines.top':False,'axes.spines.right':False})
    val=read(RUN/'validation_results.json')
    test=read(RUN/'test_results.json')
    selection=read(RUN/'selection.json')
    summary=read(RUN/'summary.json')
    manifest=read(BASE/'features/manifest.json')
    prereg=read(RUN/'preregistered.json')
    keys=['difference','embedding','fusion','diff_peak','embedding_change_peak']
    labels=['차분 TCN','임베딩 TCN','특징 결합 TCN','차분 피크\n(비학습)','임베딩 변화 피크\n(비학습)']
    x=np.arange(len(keys));width=.34
    fig,axs=plt.subplots(2,1,figsize=(12,8.6),gridspec_kw={'height_ratios':[1.2,1]})
    fig.patch.set_facecolor('#f7f9fc')
    for ax in axs:
        ax.set_facecolor('#f7f9fc');ax.set_ylim(0,100);ax.set_axisbelow(True);ax.grid(axis='y',alpha=.2)
        ax.set_xticks(x,labels);ax.set_ylabel('%')
    a=[val[k]['best']['micro']['1']['f1']*100 for k in keys]
    b=[test['results'][k]['micro']['1']['f1']*100 for k in keys]
    for bars in [axs[0].bar(x-width/2,a,width,label='검증 16원본',color='#2463a6'),
                 axs[0].bar(x+width/2,b,width,label='최종 확인 4원본',color='#ea9236')]:
        axs[0].bar_label(bars,fmt='%.1f',padding=3)
    axs[0].set_title('경계 F1 · 허용오차 ±1초',loc='left',fontsize=15)
    axs[0].legend(frameon=False,loc='upper right')
    p=[test['results'][k]['micro']['1']['precision']*100 for k in keys]
    r=[test['results'][k]['micro']['1']['recall']*100 for k in keys]
    for bars in [axs[1].bar(x-width/2,p,width,label='정밀도',color='#168e8c'),
                 axs[1].bar(x+width/2,r,width,label='재현율',color='#8e71b7')]:
        axs[1].bar_label(bars,fmt='%.1f',padding=3)
    axs[1].set_title('최종 확인 · 차분 TCN 대비: 결합은 오탐을 줄였지만 놓친 경계는 더 많음',loc='left',fontsize=14)
    axs[1].legend(frameon=False,loc='upper left',ncol=2)
    fig.suptitle('AI50 초기 비교: 학습형 결합의 개선은 아직 확인되지 않음',fontsize=19,x=.07,ha='left',y=.98)
    fig.text(.07,.925,'미검수 AI 참조와의 일치도 · 사람 기준 정확도 아님 · 각 방법의 임계값은 검증에서 고정',fontsize=11,color='#465469')
    fig.text(.07,.025,'검증에서 선택한 TCN은 차분 모델입니다. 최종 4원본의 결과를 보고 모델을 다시 선택하지 않았습니다.',fontsize=10,color='#465469')
    fig.subplots_adjust(left=.07,right=.98,top=.86,bottom=.12,hspace=.55)
    fig.savefig(HERE/'comparison.png',dpi=180,facecolor=fig.get_facecolor())
    plt.close(fig)
    names=['차분 TCN (검증 선택)','임베딩 TCN','특징 결합 TCN','차분 피크 (비학습)','임베딩 변화 피크 (비학습)']
    rows=[]
    for key,name in zip(keys,names):
        m=test['results'][key]['micro'];v=val[key]['best']['micro']['1']
        rows.append(f"| {name} | {100*v['f1']:.2f}% | {100*m['1']['precision']:.2f}% | {100*m['1']['recall']:.2f}% | {100*m['1']['f1']:.2f}% | {100*m['3']['f1']:.2f}% | {m['1']['fp']} |")
    fit_s=0;peak=0
    for mode in ['difference','embedding','fusion']:
        for seed in [104,205]:
            record=read(RUN/mode/f'seed{seed}'/'checkpoint.json')
            fit_s+=record['runtime']['training_s']
            peak=max(peak,record['runtime']['cuda_peak_allocated_bytes'])
    text=f'''# AI50 모듈형 전환 검출 — 초기 실험 결과

Jira: [S15P31E109-128](https://ssafy.atlassian.net/browse/S15P31E109-128). 모델 제작·초기 비교·로컬 실험 인덱스 등록을 완료했습니다. **모든 산출물은 현재 로컬 미커밋·미공유**입니다.

차분·임베딩 특징을 공통 시각/캐시/학습/평가 규격으로 연결하고, 세 모드의 TCN 여섯 개를 실제 학습했습니다. 이번 조건에서 **결합이 검증 성능을 개선하지 않았으며 비학습 기준선보다 좋은 학습 모델도 확인되지 않았습니다.** 파이프라인과 체크포인트는 확보했지만, 결합의 유효성이나 새 영상에 대한 안정적인 일반화는 입증되지 않았습니다.

아래 수치는 **미검수 AI 라벨과의 경계 일치도**이며 사람 정답 정확도가 아닙니다. 출처가 다른 최종 자료는 4원본뿐입니다.

![초기 결과 비교](coordination/comparison.png)

## 데이터와 실제 학습 대상

- 입력 commit: `c19dd00720751f2aae3b950cce6f8ad67b04e1dd`; 최신76원본 중 사전에 정한50원본/65편집클립/354.18분을 동결했습니다.
- 원본·기록된 출처 그룹을 넘기지 않고 학습30원본/45클립, 검증16원본/16클립, 최종4원본/4클립으로 나눴습니다. 2,241 AI 구간의 `reviewed:false`를 보존했습니다.
- 계산 창 이음새·클립 양끝의 닫힌 불확실 구간은 양성/음성 목표 모두에서 제외했습니다. 미라벨을 배경 정답으로 만들지 않았습니다.
- 전체65클립에서 실제 PTS 관측21,268개를 추출했습니다. 고정 MobileNet V3 Small 임베딩576차원과 3×3 지역 차분45차원입니다. 특징 캐시에 라벨은 없습니다.
- 4개 짧은 TRAIN 클립은 마스크 적용 후 유효 loss 표본이0이라 update sampling에서만 제외했습니다. 실제 가중치 수정에 기여한 공통 풀은 **29원본/41클립/11,917표본**입니다. 원 데이터와 정규화 입력은 유지했습니다. 제외ID·사유는 preregistration에 있습니다.

## 고정된 비교 조건

기존 인코더는 고정했습니다. 학습 대상은 특징별16채널 연결부·결합부·폭32 시간 모델·전환 출력부입니다. 비인과 TCN(kernel3,dilations1/2/4), Adam lr0.001, 시드104/205, 모드마다400업데이트로 총2,400회 수정했습니다. 공통 풀과 시드별 클립 일정은 세 모드에서 같고 정규화는 TRAIN의 유효 관측만 사용했습니다.

경계 목표는 반경1초 삼각형이며 fractional PTS를 보존합니다. 검증 micro F1±1초로 임계값0.1~0.9를 선택하고 2초 NMS를 적용했습니다. 최종 평가 전에 코드·체크포인트·선택 해시를 고정했습니다. 허용오차±3초는 별도 보조 지표이며 사후에 주지표를 바꾸지 않았습니다.

## 결과

| 방법 | 검증 F1 ±1초 | 최종 P ±1초 | 최종 R ±1초 | 최종 F1 ±1초 | 최종 F1 ±3초 | 최종 FP |
|---|---:|---:|---:|---:|---:|---:|
{chr(10).join(rows)}

검증에서 선택한 **학습 모델은 차분 TCN 두 시드의 앙상블**입니다. 비학습 임베딩 변화 피크의 검증 F1(46.54%)이 더 높았다는 사실도 함께 보존합니다. 최종 확인에서는 결합이 차분 TCN 대비 FP298→164로 줄였으나 TP49→44, FN43→48로 누락이 늘었습니다. 최종 결과로 선택 모델을 바꾸지 않았습니다.

최종 AI 참조 경계92개 중 짧은 AI 구간(≤3초)에 인접한 경계는58개입니다. 차분/임베딩/결합 TCN의 ±1초 누락은 각각26/32/31개입니다. 이는 의미가 독립 검수된 '짧은 사건 정답'이 아닌 AI 구간 기반 부분집합입니다. 원본별 점수, 후보 시각, FP·FN, 일대일 매칭과 오차는 JSON에 있습니다.

## 시간·검증

- 입력 준비(선택 LFS 다운로드44개·복사·해시):940.856초. 미디어65개5,340,378,492bytes 전체 SHA/크기 검증 완료.
- 특징 추출: 디코딩 {manifest['decode_s']:.3f}초, GPU 임베딩 {manifest['embedding_s']:.3f}초, 추출 wall {manifest['elapsed_s']:.3f}초. 전송 대기와 겹치므로 준비 시간을 단순 합산하지 않습니다. 현 구현의 비용은 디코딩에 집중됐습니다.
- 여섯 학습: 총{fit_s:.3f}초, 최대 CUDA allocated {peak:,}bytes ({peak/1024**2:.2f}MiB). 프로세스 전체 메모리나 서버 서빙 성능을 뜻하지 않습니다.
- 최종 CPU 추론·평가: 다섯 방법 합계 {test['inference_evaluation_s']:.3f}초. **영상 디코딩·특징 추출·특징 파일 로딩은 제외**한 수치입니다.
- 데이터 테스트7개(생략0), 모델 테스트15개 통과. 실제 TCN GPU→CPU 재현 최대 차이2.98e-7 <1e-5. 인코더 별도 첫4표본 재현 차이7.63e-6 <1e-4.
- 조율 독립 검사: 모든65 NPZ의 SHA/지문/차원/PTS/마스크와 실제 학습 풀 일치 PASS. 경계 매칭6,000합성 사례 및 검증·최종200개 clip/tolerance 행의 계산과 선택 규칙 PASS. AI 주석 내용의 사실성은 검증하지 않았습니다.

## 한계와 다음 판단

1. 사람 정답 평가가 없으므로 이번 결과는 AI 참조 재현입니다. 기존 검수본이나 독립 검수 자료의 성능으로 바꾸어 말할 수 없습니다.
2. TRAIN은 하나의 큰 수집 그룹이고 최종4원본은 다른 도메인입니다. 작은 외부 확인 성능을 일반화 성능으로 확정할 수 없습니다. 현재 그룹 체계로 strict group OOF가 불가능해 **KTS·출력 stacking은 실행하지 않았습니다.**
3. 지역 차분도224→96 축소 이후 계산합니다. 작은 팬·소금 투입 단서가 남는지 보장하지 않습니다. ROI·더 높은 공간 해상도는 아직 비교하지 않았습니다.
4. 모든 방법의 선택 임계값이 탐색 하한0.1입니다. 최종 결과를 본 뒤 범위를 확장하거나 재학습하지 않았습니다. 후속 실험은 별도 사전 규격과 검증 선택으로 진행해야 합니다.
5. 새 방법을 연결할 초기 규격은 구현했지만 행동/상태 보조 학습, 자동 ROI, API 프레임 정책, AWS 배포는 범위 밖입니다.

다음에는 새 모델을 무작정 늘리기보다, 검증 자료에서 학습 모델이 비학습 기준선보다 약한 원인(목표 분포·최적화·시각 단서 보존)을 먼저 분석하는 것이 타당합니다. 이번 최종4원본을 반복 튜닝한 뒤 독립 테스트라고 재사용하지 않습니다.

## 파일과 재실행

- [고정 규격](PROTOCOL.md), [설정](config.yaml), [실행 진입점](run.py), [조율 이력](PROGRESS.md).
- [데이터 작업 보고서](reports/worker1.md), [모델 작업 보고서](reports/worker2.md), [세션 식별자](coordination/threads.json).
- [학습 사전 등록](runs/ai50_fixed400_v1/preregistered.json), [검증 결과](runs/ai50_fixed400_v1/validation_results.json), [고정 선택](runs/ai50_fixed400_v1/selection.json), [최종 결과](runs/ai50_fixed400_v1/test_results.json).
- 학습 가중치: `runs/ai50_fixed400_v1/{{difference,embedding,fusion}}/seed{{104,205}}/checkpoint.pt`. 선택 차분 앙상블은 두 difference 체크포인트를 함께 사용합니다. 각 파일에 설정·정규화·가중치·optimizer·clip 일정·데이터/코드 지문이 있습니다.
- [특징 독립 검사](coordination/feature_verification.json), [평가 독립 검사](coordination/evaluation_verification.json), [인덱스 등록 기록](coordination/index-pending.json).

저장소 루트에서 CUDA Python을 사용합니다. 기존 완료 자료는 덮어쓰지 않습니다.

```powershell
& ./tmp/cooking_temporal_pilot_20261020/.venv-cuda/Scripts/python.exe experiments/boundary_detection/20261022_S15P31E109-128_modular_ai50/run.py verify
```

같은 고정 조건을 재학습하려면 `train --run <새 폴더>`를 사용합니다. 기존 run은 거절합니다. 새 학습 후 `evaluate --run <새 폴더>`는 선택 파일이 먼저 고정된 경우에만 실행됩니다. config.yaml은 JSON 호환 YAML로 초기 규격을 기록하며 동결된 학습 코드의 조건을 몰래 바꾸지 않습니다.

이 실험에서 새 생성형 모델/API 호출·새 인코더 다운로드·Git push/merge·AWS 변경은 하지 않았습니다. 과거 AI 제공자 원문과 보고된 실제 모델/사용량은 원본 provenance 그대로 보존합니다.
'''
    (BASE/'README.md').write_text(text,encoding='utf-8')
    print('Wrote README.md and coordination/comparison.png from frozen results; no model execution')


if __name__=='__main__':
    main()
