"""Build the measured failure-inclusive report and all 89 original-video observations."""
import csv,pathlib,json
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager
from cache_scores import HERE,OLD,core,fixed

def main():
    _,split,receipts,audit=fixed.inputs(core.read(OLD/'config.yaml'))
    r0=core.read(HERE/'runs/decode_v1/results.json')
    methods=[('기존 Gemma TCN',r0['baseline']),('검출 규칙 조절',r0['primary']),
        ('차분 TCN',core.read(HERE/'runs/train_v1/results.json')),
        ('시간 보정 공동 학습',core.read(HERE/'runs/localize_v1/results.json')),
        ('전역 구간 분할 + TCN',core.read(HERE/'runs/segment_v1/results.json'))]
    font=font_manager.FontProperties(fname=str(HERE.parents[0]/'20261020_S15P31E109-105_s1_cross_benchmark/validation/PretendardVariable.ttf'))
    font_manager.fontManager.addfont(font.get_file());plt.rcParams['font.family']=font.get_name();plt.rcParams['axes.unicode_minus']=False
    fig,axes=plt.subplots(1,2,figsize=(13,4.8),layout='constrained');names=[n for n,_ in methods];x=np.arange(len(names))
    for ax,kind,title in zip(axes,['validation','test'],['검증 4편: 설정 선택에 사용','테스트 6편: 개발 과정에서 노출된 영상']):
        tp=[r[kind]['1']['tp'] for _,r in methods];fp=[r[kind]['1']['fp'] for _,r in methods];fn=[r[kind]['1']['fn'] for _,r in methods]
        for values,pos,color,label in [(tp,-.26,'#167d8d','찾은 경계'),(fp,0,'#dc8543','불필요한 경계'),(fn,.26,'#ba4f64','놓친 경계')]:
            bars=ax.bar(x+pos,values,width=.24,color=color,label=label);ax.bar_label(bars,padding=2,fontsize=9)
        ax.set_xticks(x,names,rotation=23,ha='right',fontsize=9);ax.set_ylim(0,100);ax.set_ylabel('경계 수');ax.set_title(title);ax.grid(axis='y',alpha=.15);ax.set_axisbelow(True)
    axes[0].legend(loc='upper right',fontsize=9);fig.suptitle('정답과 ±1초 안에서 일대일 매칭 · 모든 후속 설정은 검증 영상만으로 선택',fontsize=13)
    fig.savefig(HERE/'comparison.png',dpi=160);plt.close(fig)
    obs=core.read(HERE/'runs/baseline_audit/visual_observations.json');cases={c['case_id']:c for c in core.read(HERE/'runs/baseline_audit/cases.json')}
    appendix=['# 89개 오류의 원본 영상 관찰','',
        '각 제목의 영상 ID는 OID 앞 12자리다. 전체 OID·라벨 경로·검수 JSON 경로·점수·매칭 모호성은 cases.json에 있다. 아래는 에이전트가 원본 영상의 샘플 프레임을 직접 확인한 관찰이다. 전체 영상을 사람이 다시 검수했다는 의미가 아니다. 라벨은 수정하지 않았다.','']
    categories={'low':'실제 변화가 있지만 낮은 점수','timing':'사람 단계 시작과 시각 단서의 시점 차이','quiet':'시각 변화가 작은 전환 또는 장면','competition':'인접 정답 간 일대일 할당 경쟁','repeat':'같은 사람 단계 안의 세부·반복 동작','start':'첫 단계 안의 추가 검출'}
    for r in obs['records']:
        c=cases[r['case_id']];appendix += [f"## {r['case_id']} · {r['video_id']} · {r['time_s']:.3f}초",'',f"**{categories[r['category']]}** — {r['observation']}",'',f"기준 라벨: {c['label']}. 전체 OID: `{r['oid']}`.",'',f"라벨: `{c['reference_path']}` / 검수: `{c['review_path']}`.",'',f"![{r['case_id']} 원본 전후 프레임]({r['evidence'].replace(chr(92),'/')})",'']
    (HERE/'audit_cases.md').write_text('\n'.join(appendix),encoding='utf-8')
    lines=['# Gemma S1: 놓친 17개·불필요한 72개 경계의 원본 영상 분석','',
        '분석과 4가지 개선 실험을 수행했으나, **테스트 6편에서 ±1초 재현율 향상과 과검출 감소를 동시에 달성하지 못했다. 기존 모델과 분당 4개 정책을 대체하지 않는다.** 검증에서 좋아진 설정이 테스트에서도 좋아진다고 주장하지 않는다.','',
        '[Jira S15P31E109-121](https://ssafy.atlassian.net/browse/S15P31E109-121). 이 보고서·코드·모델·이미지는 로컬 미커밋·원격 미공유다. 개선 목표가 미충족이므로 Jira는 진행 중으로 유지한다.','',
        '## 실제 영상에서 확인한 원인','',
        '- 과검출 72개: 같은 단계 안의 반복·세부 동작 55개, 사람 경계와 시점 차이 7개, 새 동작이 명확하지 않은 장면 6개, 첫 단계 내부 4개.',
        '- 누락 17개: 실제 변화가 있지만 낮은 점수 4개, 사람 단계 시작과 시각 단서의 시점 차이 5개, 조용한 단계 전환 5개, 가까운 두 정답에 예측 하나가 경쟁하는 경우 3개.',
        '- 고정 분당 4개 정책은 정답 46개인 6편에 101개를 출력한다. 모든 정답을 찾아도 최소 55개가 남는다. 현재는 17개를 놓쳐 불필요한 경계가 55+17=72개다. 후보 순위를 강제로 정해진 수만큼 채우는 구조가 과검출의 직접 요인이다.',
        '- `f8e7f7b814e3` 69.5초: 69~70초 쌀 용기, 70.5초 흰 쌀 더미가 보이지만 기존 ±1초 최고 점수는 약 0.052다. 낮은 점수의 실제 투입을 복구해야 하므로 높은 임계값만으로 해결되지 않는다.',
        '- `e278c5b57242` 41→42초: 양파 투입 뒤 손이 물러나고 조용한 조리 단계로 넘어간다. 예측 41초 하나로 두 경계를 맞출 수 없어 일대일 매칭에서 누락이 생긴다. 17개 중 이런 할당 모호성이 3개이며 특정 FN의 정체가 바뀔 수 있어도 TP29/FP72/FN17 합계는 같다.',
        '- `f52dc07b0853` 11·13·19초: 기름이 놓여 있는 첫 단계에서 명확한 새 손·도구 동작 없이 경계가 생겼다. `f8e7f7b814e3` 171초 이후의 여러 경계는 같은 서빙 단계 안의 반복 떠담기다.',
        '- 시각 관찰은 가능한 실패 기전을 설명한다. 영상만으로 신경망 내부의 인과 원인을 확정하거나 사람 라벨이 틀렸다고 판단하지 않는다.','',
        f"![쌀 투입 누락 FN14]({(HERE/'runs/baseline_audit/individual/FN14.jpg').as_posix()})",'',
        f"![새 동작 없는 기름 장면 FP48]({(HERE/'runs/baseline_audit/individual/FP48.jpg').as_posix()})",'',
        '## 비교 결과','',
        '원래 Teacher–Student와 같은 훈련 22편·검증 4편·테스트 6편, 정답 경계 289·84·46개를 유지했다. seed 104/205/306/407/508 평균이다. 라벨 이름 분류를 평가하지 않고 구간 시작점만 일대일 매칭한다.','',
        '| 방법 | 검증 재현율 | 검증 FP | 테스트 찾음 / 놓침 | 테스트 재현율 | 테스트 FP | 테스트 F1 |','|---|---:|---:|---:|---:|---:|---:|']
    for name,r in methods:
        v=r['validation']['1'];t=r['test']['1'];lines.append(f"| {name} | {v['recall']:.2%} | {v['fp']} | {t['tp']} / {t['fn']} | {t['recall']:.2%} | {t['fp']} | {t['f1']:.2%} |")
    lines+=['',f"![비교 결과]({(HERE/'comparison.png').as_posix()})",'',
        '## 구현과 선택 방식','',
        '1. 기존 5개 모델 점수를 재사용한 임계값·평활화·최소 간격·국소 최고점/고득점 구간 양끝 조합 3,360개를 동결했다. 검증에서 선택된 threshold0.7/구간 양끝/간격4초는 과검출을 줄이지만 테스트 재현율을 크게 낮췄다.',
        '2. 시간 차분·부호 차분·대칭 문맥 차분·정규화 강화·조기 체크포인트 등 6설정×5seed를 새로 학습했다. 각200updates, 총6,000. 검증에서 차분16채널 TCN이 선택됐지만 테스트에서는 TP24로 낮아졌다.',
        '3. 경계 근처 ±2초 분류와 최대 ±3초의 연속 보정량을 공동 학습했다. 3특징×5seed×300updates=4,500. 검증이 선택한 대칭 문맥 모델은 보정량을 적용하지 않는 설정(correction=0)이었다. 시간 회귀를 적용해야 더 좋다고 주장하지 않는다.',
        '4. Gemma의 구간 내 특징 변화 비용과 경계 수 벌점을 전역 동적 계획법으로 최소화하고 기존 TCN 점수로 벌점을 보조했다. RBF 척도는 훈련 특징에서만 추정했다. 검증에서 선택된 RBF/penalty2/TCN비중0.75/최소2초도 테스트에서 TP22로 낮아졌다.',
        '각 실험은 설정 목록과 선택 기준을 먼저 기록하고, 검증 FP<46 조건에서 TP 최대→FP 최소→고정 순서로 하나를 선택한 뒤 테스트를 계산했다. 테스트에서 더 좋아 보이는 다른 설정을 골라 보고하지 않았다. 단, 후속 실험의 착상에는 앞 실험의 실패와 이번 테스트 오류 분석이 반영됐다. 따라서 테스트 6편은 이미 노출된 개발 자료이며 새 최종 일반화 평가가 아니다.',
        '정답 경계 밀도는 훈련 2.87개/분, 검증 3.80개/분, 테스트 1.83개/분으로 다르다. 경계 밀도 차이는 직접 측정된 사실이다. 영상별 단계 묶음 차이까지 얼마나 영향을 줬는지는 별도 검증이 필요하다. 검증 성능 향상이 테스트로 이어지지 않은 원인을 분리하려면 추가 source-group 개발 분할 검증이 필요하다. 현재 22/4/6 고정 비교를 임의로 바꾸거나 테스트에 맞춰 라벨을 수정하지 않았다.','',
        '## 파이프라인','',
        '```mermaid','flowchart LR','  A[검수 체크된 사람 구간] --> B[22 훈련 / 4 검증 / 6 개발 테스트 고정]',
        '  C[원본 영상 · SHA 검증] --> D[89 오류 · 623 샘플 프레임 관찰]',
        '  B --> E[고정 Gemma 특징 · 5 seed TCN]', '  D --> F[유한 개선 설정을 사전 기록]', '  E --> F',
        '  F --> G[검증에서 설정 선택]', '  G --> H[선택 SHA 동결]', '  H --> I[테스트 결과 · 독립 검증]',
        '  I --> J[재현율 상승과 FP 감소 동시 미달 · 기존 유지]', '```','',
        '## 증거와 재현','',
        '- [89개 개별 관찰](audit_cases.md), `runs/baseline_audit/cases.json`: 영상 전체 OID, 정확한 라벨·검수 경로, 점수·순위, 개별 이미지 해시.',
        '- `runs/baseline_audit/input_receipt.json`: 원본6개 SHA=OID, 기존 예측·점수 해시, 최대 일대일 매칭과 대체 할당 검사.',
        '- `runs/baseline_audit/frame_receipts.json`: 623개 RGB 해시, 요청 시각, OpenCV 보고 시각. 샘플 시각은 독립 검증된 정확한 PTS가 아니며 전체 영상 재생 검토도 아니다.',
        '- `runs/baseline_audit/clips`: FN09·FN14·FP48·FP65의 원본 움직임을 보존한 8초 로컬 영상 발췌. 리사이즈·무음, 원본은 불변.',
        '- 각 `runs/*_v1/protocol.json`, `selection_freeze.json`, `validation_grid.json`, `results.json`, 모델 receipt 및 source_snapshot.py.',
        '- `verification.json`, `followup_verification.json`: train-only 정규화, 체크포인트 재추론, 점수 배열 bitwise 재현, 검증 선택 재계산, 독립 그래프 매칭, 전역 최적화 소규모 완전 탐색.',
        '- 새 모델45개·총10,500updates. 새 인코더 추론·유료 API 호출·다운로드0. 검수 체크 변경0, 라벨 변경0.','',
        '## 현재 판단과 남은 일','',
        '4가지 구현은 실험 후보로 보존하고 기존 모델을 대체하지 않는다. 재현율을 높이면서 과검출을 줄였다는 결론은 낼 수 없다. 다음 개선의 우선 검증 대상은 반복 동작과 단계 전환을 구분하는 구간 단위 학습, 촘촘한 경계의 별도 처리, source-group별 교차 검증을 통한 임계값 안정성이다. 새로운 성능 주장을 하려면 이번에 본 영상과 분리한 평가 자료가 필요하다.']
    (HERE/'report.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    records=[]
    for name,items in split.items():records.append(dict(split=name,videos=len(items),duration_s=sum(i['duration_s'] for i in items),boundaries=sum(len(i['bounds']) for i in items)))
    core.dump(HERE/'outcome.json',dict(status='analysis_complete_improvement_not_achieved',adopted=False,baseline_retained=True,
        original_errors=89,visual_counts=obs['counts'],methods=[dict(name=n,validation=r['validation']['1'],test=r['test']['1']) for n,r in methods],
        split_density=records,new_models=45,updates=10500,paid_calls=0,jira='S15P31E109-121',remaining='Simultaneous recall increase and FP decrease; Jira remains in progress.',report_sha256=core.sha(HERE/'report.md')))
    print(json.dumps(records),flush=True)

if __name__=='__main__':main()
