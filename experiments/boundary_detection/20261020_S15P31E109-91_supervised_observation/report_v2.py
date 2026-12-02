"""Report A curves, exact-native-frame controls, failures and practical limits."""
import csv
import argparse
import json
from pathlib import Path
import numpy as np
from run import ROOT,HERE,sha,dump
from train_v2 import BUDGETS,boundary_hits,order_frames,uniform_pair_indices,load

MOBILE='20261020_full40_mobile_v1'
DINO='20261020_full40_dino_v1'
BASELINE='20261020_nonlearned_dino_rbf_v1'


def summarize_native(items,native,predictions,mode):
    result={}
    for cohort in ['expanded','common_32']:
        curve=[]
        for budget in ['1','3','6','12']:
            per_video=[];frames=0;duration=0.
            for item in items:
                refs=[r for r in item['references'] if cohort=='expanded' or r['in_dataset']]
                if not refs:continue
                selection=native[item['id']][budget]
                count=selection['selected_frames']
                if mode=='native':indices=np.asarray(selection['selected_indices'],dtype=int)
                elif mode=='uniform_pairs':indices=uniform_pair_indices(len(item['times']),count) if count>=2 else np.arange(count)
                else:indices=np.sort(order_frames(predictions[item['id']])[:count])
                assert len(indices)==count and len(set(indices))==count
                rates=[];hit=total=0
                for ref in refs:
                    hits=boundary_hits(item['times'][indices],ref['boundaries'])
                    if len(hits):rates.append(float(hits.mean()))
                    hit+=int(hits.sum());total+=len(hits)
                per_video.append(dict(id=item['id'],group=item['group'],rate=float(np.mean(rates)) if rates else None,hits=hit,total=total,selected_frames=count))
                frames+=count;duration+=item['duration_s']
            valid=[r['rate'] for r in per_video if r['rate'] is not None]
            hits=sum(r['hits'] for r in per_video);total=sum(r['total'] for r in per_video)
            curve.append(dict(candidate_budget_per_minute=int(budget),unique_frames=frames,actual_fps=frames/duration,
                              macro_video_A=float(np.mean(valid)),pooled_A=hits/total,hits=hits,total=total,per_video=per_video))
        result[cohort]=curve
    return result


def bootstrap_delta(a,b,seed=631,repetitions=2000):
    aa={r['id']:r for r in a if r['rate'] is not None};bb={r['id']:r for r in b if r['rate'] is not None}
    common=sorted(set(aa)&set(bb));groups=sorted({aa[k]['group'] for k in common})
    values={g:[aa[k]['rate']-bb[k]['rate'] for k in common if aa[k]['group']==g] for g in groups}
    rng=np.random.default_rng(seed);samples=[]
    for _ in range(repetitions):
        chosen=rng.choice(groups,len(groups),replace=True)
        samples.append(float(np.mean([x for g in chosen for x in values[g]])))
    return dict(macro_video_delta=float(np.mean([aa[k]['rate']-bb[k]['rate'] for k in common])),
                group_bootstrap_95pct=np.quantile(samples,[.025,.975]).tolist(),groups=len(groups),repetitions=repetitions,
                interpretation='Exploratory paired source-cluster resampling; development-exposed collection, multiple methods inspected, not confirmatory significance.')


def main(args):
    out=HERE/'runs'/args.run
    if out.exists():raise RuntimeError('Report run exists')
    out.mkdir(parents=True)
    inputs={name:HERE/'runs'/run for name,run in [('mobile',args.mobile_run),('dino',args.dino_run),('baseline',args.baseline_run)]}
    for name,path in inputs.items():assert json.loads((path/'protocol.json').read_text(encoding='utf-8'))['status']=='completed'
    summary={};source_hashes={}
    for group,path in inputs.items():
        source_hashes[group]=dict(protocol_sha256=sha(path/'protocol.json'),summary_sha256=sha(path/'summary.json'))
        data=json.loads((path/'summary.json').read_text(encoding='utf-8'))
        for method,result in data.items():
            if group=='mobile':
                if method in ['uniform','uniform_pairs']:continue
                summary['mobile_'+method]=result
            elif group=='dino':
                if method in ['diff_mlp','diff_tcn','uniform','uniform_pairs','raw_diff','raw_hsv']:continue
                summary['dino_'+method]=result
            else:summary[method]=result
    receipts=['runs/20261020_features_mobile_diff_cached_v1/receipts.json','runs/20261020_features_mobile_diff_remaining_v1/receipts.json']
    receipts+=args.extra_receipts
    items,cohort_path=load([HERE/p for p in receipts],False,cohort_path=HERE/args.cohort)
    frozen=json.loads(cohort_path.read_text(encoding='utf-8'));counts=frozen['summary'];n=len(items)
    assert n==counts['unique_videos']
    ref_count=sum(len(i['references']) for i in items);boundary_count=sum(len(r['boundaries']) for i in items for r in i['references'])
    assert sum(len(r['boundaries']) for i in items for r in i['references'] if r['in_dataset'])==419
    native=json.loads((inputs['baseline']/'native_rbf_selections.json').read_text(encoding='utf-8'))
    native_results={name:summarize_native(items,native,{},mode) for name,mode in [('native_dino_pelt_rbf','native'),('uniform_pairs','uniform_pairs')]}
    for group in ['mobile','dino']:
        for key in ['diff_mlp','diff_tcn','vector_mlp','vector_tcn','fusion_mlp','fusion_tcn']:
            if group=='dino' and key.startswith('diff_'):continue
            with np.load(inputs[group]/(key+'_oof_scores.npz')) as loaded:pred={k:loaded[k].copy() for k in loaded.files}
            native_results[group+'_'+key]=summarize_native(items,native,pred,'scores')
    comparisons={}
    for name,curves in native_results.items():
        if name in ['native_dino_pelt_rbf','uniform_pairs']:continue
        comparisons[name]={}
        for cohort in ['expanded','common_32']:
            comparisons[name][cohort]=[]
            for r,base,pairs in zip(curves[cohort],native_results['native_dino_pelt_rbf'][cohort],native_results['uniform_pairs'][cohort]):
                assert r['unique_frames']==base['unique_frames']==pairs['unique_frames']
                comparisons[name][cohort].append(dict(candidate_budget_per_minute=r['candidate_budget_per_minute'],
                                                       vs_native_rbf=bootstrap_delta(r['per_video'],base['per_video']),
                                                       vs_uniform_pairs=bootstrap_delta(r['per_video'],pairs['per_video'])))
    dump(out/'curves.json',summary);dump(out/'native_exact_frame_controls.json',native_results);dump(out/'paired_cluster_deltas.json',comparisons)
    # Budget efficiency is discrete: report actually tested counts, never interpolate an unmeasured claim.
    efficiency={}
    for name,result in summary.items():
        efficiency[name]={}
        for cohort in ['expanded','common_32']:
            data=result if cohort=='expanded' else result['common_32_original_references']
            efficiency[name][cohort]={}
            for threshold in [.5,.75,.9]:
                feasible=[r for r in data['curve'] if r['macro_video_rate']>=threshold]
                best=min(feasible,key=lambda r:r['selected_frames']) if feasible else None
                efficiency[name][cohort][str(threshold)]=None if best is None else dict(unique_frames=best['selected_frames'],budget_fps=best['budget_fps'],observed_A=best['macro_video_rate'])
    for name,cohorts in efficiency.items():
        for cohort,thresholds in cohorts.items():
            for threshold,value in thresholds.items():
                if value is None:continue
                for baseline in ['uniform_pairs','dino_pelt_rbf_persistence']:
                    control=efficiency[baseline][cohort][threshold]
                    value['frame_reduction_vs_'+baseline]=None if control is None else 1-value['unique_frames']/control['unique_frames']
    dump(out/'budget_efficiency.json',efficiency)
    labels={'uniform_frames':'균일 개별 프레임','uniform_pairs':'균일 프레임 쌍','dino_novelty':'비학습 DINO novelty','dino_pelt_rbf_persistence':'비학습 RBF 점수 + 고정 S2',
            'mobile_raw_hsv':'비학습 HSV','dino_raw_vector':'비학습 DINO 인접 변화','mobile_diff_tcn':'차분 TCN','mobile_vector_tcn':'소형 벡터 TCN','mobile_fusion_tcn':'차분 + 소형 벡터 TCN',
            'dino_vector_tcn':'DINO 벡터 TCN','dino_fusion_tcn':'차분 + DINO 벡터 TCN'}
    shown=[k for k in labels if k in summary]
    lines=['# S1 지도 학습과 관측 예산 비교','', 'Jira: S15P31E109-91 · 기존에 개발에서 노출된 자료의 그룹 교차 검증. 독립 최종 평가가 아님.','',
           f'이 동결 Run은 검수 체크가 있는 {n}편·{ref_count}개 개인 참조·{counts["checked_segments"]}개 구간을 사용했다. 과거 AI 처리 이력으로 체크를 취소하거나 검수 상태를 승격하지 않았다. '+('신규 청경채의 11/11 체크 완료 참조를 포함했고 과거 작성자 미입력 0/8 파일은 제외했다.' if n==41 else '청경채 신규 검수 전의 40편 결과를 보존한 Run이다. 이후 검수된 청경채는 별도 41편 확장 Run에서 포함한다.'),'',
           '## A–고유 프레임 예산 곡선','',
           '전 구간 2fps 특징에서 S1 점수를 계산한다. S2는 모든 점수 방식에 같은 고정 규칙을 적용한다. 선택한 프레임 중 `left < 사람 경계 <= right`이고 `right-left <=1초`일 때만 A 포착이다. 가까운 쌍만으로 포착이라고 하지 않는다. 아래 예산은 후보 개수가 아니라 중복을 제거한 실제 프레임 수를 영상 길이로 나눈 값이다.','']
    for cohort,title in [('common_32','공통 32편·기존 32개 참조 (419경계)'),('expanded',f'확장 {n}편·{ref_count}개 개인 참조 ({boundary_count}경계)')]:
        lines+=['### '+title,'','| 방법 | 0.1fps | 0.25fps | 0.5fps | 1fps |','|---|---:|---:|---:|---:|']
        for name in shown:
            data=summary[name] if cohort=='expanded' else summary[name]['common_32_original_references']
            curve={r['budget_fps']:r['macro_video_rate'] for r in data['curve']}
            lines.append('| '+labels[name]+' | '+' | '.join(f'{100*curve[b]:.1f}%' for b in [.1,.25,.5,1.])+' |')
        lines+=['','영상별로 개인 참조 A를 평균한 뒤 영상 간 단순 평균한 macro 값이다. pooled 집계도 JSON에 보존했다.', '']
    lines+=['## 원래 PELT RBF와 고유 프레임 수를 정확히 맞춘 비교','',
            f'기존 32편의 native PELT 후보를 해시로 고정해 재사용하고 {n-32}편만 같은 검출 설정으로 확장했다. 각 native 후보의 전후 0.5초 프레임을 선택하고 중복을 제거했다. **각 영상에서 나온 바로 그 고유 프레임 수**에 균일 프레임 쌍과 학습 S1을 맞춰 다시 채점했다. native PELT에는 부족분을 채우지 않았다. 위의 RBF 점수 곡선은 이 native 결과를 여러 벌점 예산에 걸쳐 점수로 변환한 별도 고정-S2 비교이며 원래 PELT와 구분한다.','']
    for cohort,title in [('common_32','공통 32편'),('expanded',f'확장 {n}편')]:
        lines+=['### '+title,'','| 방법 | 후보 상한 1/분 | 3/분 | 6/분 | 12/분 |','|---|---:|---:|---:|---:|']
        for name in ['native_dino_pelt_rbf','uniform_pairs','mobile_diff_tcn','mobile_vector_tcn','mobile_fusion_tcn','dino_vector_tcn','dino_fusion_tcn']:
            lines.append('| '+labels.get(name,name)+' | '+' | '.join(f'{100*r["macro_video_A"]:.1f}%' for r in native_results[name][cohort])+' |')
        lines.append('| 실제 고유 프레임 수 (모든 방법 동일) | '+' | '.join(str(r['unique_frames']) for r in native_results['native_dino_pelt_rbf'][cohort])+' |')
        lines+=['','후보 상한을 실제 프레임 수로 간주하지 않았다. 실제 fps와 영상별 선택 수는 `native_exact_frame_controls.json`에 있다.','']
    lines+=['## 같은 A에 도달하는 관측 수','',
            '50%·75%·90% A를 달성한 **실제로 시험한 예산 중 최소 프레임 수**는 `budget_efficiency.json`에 있다. 두 점 사이의 미측정 성능을 보간해 절감률을 만들지 않았다. 높은 예산에서 균일 1fps가 정의상 강한 이유도 곡선에 그대로 남겼다.','',
            '## 해석 범위와 재현','',
            '- 큰 단계·세부 단계를 재라벨링하지 않고 체크된 경계를 모두 사용했다. 동일 영상의 다른 작성자는 별도 참조이며 원본 출처 그룹도 같은 폴드에 둔다.',
            '- S1 학습 타깃은 체크된 경계를 포착하는 1초 쌍의 여부다. 훈련 참조 간 경계 합집합은 학습 타깃 표현이며 합의 라벨이 아니다. 미주석 내부의 음성 타깃은 약한 가정이며 의미적 오탐 정답이 아니다.',
            '- 4개 출처 그룹 폴드에서 test=k, val=(k+1)%4, 나머지 train으로 학습했다. 2개 시드 평균의 OOF 점수다. 각 체크포인트는 검증 A로 선택했다.',
            '- 소형 인코더는 고정 MobileNetV3-small, 비교용 큰 벡터 인코더는 고정 DINOv2-base다. 특징 표현 크기와 학습 head 크기·시간을 구분한다. 영상 전체를 2fps로 분석하는 비용은 S2 관측 예산으로 줄어든 것이 아니다.',
            '- 비학습·학습 모두 영상의 미래 문맥을 쓰는 오프라인 VOD 설정이다. 실시간 스트리밍 지연 또는 서비스 P95를 측정했다고 주장하지 않는다.',
            '- 생성형·VLM 모델 API 호출 0회. A 향상은 후속 LLM 입력 기회를 확보한 근거이며 최종 동작 의미·의도·분할 정확도·LLM 비용 절감을 증명하지 않는다.',
            '- 방법별 채택은 팀 검토 전 제안이다. 모든 개발 결과와 약한 예산 구간을 공개하며 관측 순위 자체를 최종 일반화 순위로 부르지 않는다.',
            '- 실행별 protocol/receipt, source snapshot, 입력·라벨·특징 해시, model checkpoint, OOF scores, 선택 시각, 실패 기록을 보존했다. 로컬 미커밋·원격 미공유 자료다.','']
    lines+=['## 관측 프레임 수 절감 (시험한 예산 격자 기준)','',
            '| 목표 A | 방법 | 최소 시험 고유 프레임 | 균일 쌍 대비 절감 | RBF 점수+동일 S2 대비 절감 |',
            '|---|---|---:|---:|---:|']
    for threshold in ['0.5','0.75','0.9']:
        for name in ['mobile_fusion_tcn','dino_fusion_tcn']:
            value=efficiency[name]['expanded'][threshold]
            if value is None:continue
            lines.append('| '+f'{float(threshold):.0%}'+' | '+labels[name]+' | '+str(value['unique_frames'])+' | '+f'{value["frame_reduction_vs_uniform_pairs"]:.1%}'+' | '+f'{value["frame_reduction_vs_dino_pelt_rbf_persistence"]:.1%}'+' |')
    lines+=['','음수는 더 많은 관측이 필요했다는 뜻이다. 이 표는 시험 격자의 최소값이며 최적 가능한 예산을 증명하지 않는다. 원래 native RBF와의 우열은 위 영상별 동일 고유 프레임 수 비교를 우선한다.',
            '', '## 영상 끝 시각 반올림 정정','',
            'v1에서 메타데이터 반올림으로 영상 끝 3곳을 내부 경계로 센 오류를 정정했다. 시작·끝 1ms 이내를 제외했고 전체 격자 A 상한 100%를 검산했다. 현재 결과는 수정된 검증 A로 체크포인트 선택을 다시 실행한 v2다. v1 원본과 정정 이유는 `runs/endpoint_metric_erratum.json`에 보존했다.','']
    (out/'report.md').write_text('\n'.join(lines),encoding='utf-8')
    # Export a standalone scientific figure with the user's font.
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib import font_manager
    font=ROOT.parent/'review-output/cooking-temporal-pilot-20261020/Pretendard-Regular.otf'
    if not font.exists():font=next(ROOT.parent.rglob('Pretendard-Regular.otf'))
    font_manager.fontManager.addfont(str(font));plt.rcParams.update({'font.family':'Pretendard','axes.unicode_minus':False,'svg.fonttype':'path'})
    plt.style.use('dark_background');fig,axes=plt.subplots(1,2,figsize=(16,6),layout='constrained')
    for ax,cohort,title in zip(axes,['common_32','expanded'],['공통 32편 · 기존 개인 참조',f'확장 {n}편 · 동결한 개인 참조']):
        for name in shown:
            result=summary[name] if cohort=='expanded' else summary[name]['common_32_original_references']
            curve=result['curve']
            ax.plot([r['selected_frames'] for r in curve],[r['macro_video_rate']*100 for r in curve],marker='o',markersize=3,label=labels[name],alpha=.85)
        ax.set(title=title,xlabel='실제 고유 관측 프레임 수 (전체 영상 합계)',ylabel='사람 경계 전후 관측률 A (%)',ylim=(0,103))
        ax.set_xscale('log');ax.grid(alpha=.2);ax.legend(fontsize=8)
    fig.suptitle('같은 관측 예산에서 S1의 추가 가치 · 개발 자료 그룹 교차 검증',fontsize=18)
    fig.savefig(out/'budget_curves.png',dpi=160);fig.savefig(out/'budget_curves.svg');plt.close(fig)
    dump(out/'protocol.json',dict(jira='S15P31E109-91',status='completed',report_code_sha256=sha(__file__),cohort_sha256=sha(cohort_path),
                                  source_runs=source_hashes,font_sha256=sha(font),cohorts=dict(common_videos=32,common_references=32,common_boundaries=419,expanded_videos=n,expanded_references=ref_count,expanded_boundaries=boundary_count),
                                  remote_shared=False,paid_calls=0))
    print(json.dumps(dict(status='completed',report=str(out/'report.md'))),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--run',default='20261020_full40_comparison_v1')
    p.add_argument('--mobile-run',default=MOBILE);p.add_argument('--dino-run',default=DINO);p.add_argument('--baseline-run',default=BASELINE)
    p.add_argument('--cohort',default='runs/20261020_cohort_audit_v1/cohort.json');p.add_argument('--extra-receipts',nargs='*',default=[])
    main(p.parse_args())
