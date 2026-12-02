"""Summarize completed runs, keeping cohort, policy and metric definitions separate."""
from datetime import datetime,timezone
import json
from pathlib import Path
import re
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from search import HERE,sha,dump,table


def failure_record(folder):
    path=folder/'execution_failure.json'
    if not path.exists():return None
    failure=json.loads(path.read_text(encoding='utf-8'))
    assert failure['status']=='failed_partial_run_preserved'
    publication=folder/'publication_validation.json'
    assert not publication.exists() or json.loads(publication.read_text(encoding='utf-8'))['status']!='passed', 'Contradictory failed and published run'
    return dict(run=folder.name,failure_marker_sha256=sha(path),exception_type=failure['exception_type'],message=failure['message'])


def main():
    out=HERE/'summary';out.mkdir(exist_ok=True);rows=[];pending=[];failed=[];inputs={}
    folders=sorted((p for p in (HERE/'runs').glob('*_wave*')
                    if p.is_dir() and re.fullmatch(r'\d{8}_wave\d+_.+',p.name)),
                   key=lambda p:(int(re.search(r'wave(\d+)',p.name)[1]),p.name))
    for folder in folders:
        failure=failure_record(folder)
        if failure is not None:failed.append(failure);continue
        if not (folder/'validation.json').exists():pending.append(folder.name);continue
        validation=json.loads((folder/'validation.json').read_text(encoding='utf-8'))
        if validation.get('status')!='passed' or not (folder/'crossfit_summary.json').exists():continue
        # New proposal workers may finish while their independent postprocessing
        # and original-frame review are still active. Numerical completion alone
        # must not publish their policies or partially verified restrictions.
        publication=None
        if int(re.search(r'wave(\d+)',folder.name)[1])>=32:
            publication=folder/'publication_validation.json'
            if not publication.exists() or json.loads(publication.read_text(encoding='utf-8')).get('status')!='passed':
                pending.append(folder.name);continue
        protocol=json.loads((folder/'protocol.json').read_text(encoding='utf-8'));results=json.loads((folder/'crossfit_summary.json').read_text(encoding='utf-8'));n=len(protocol['inputs']);minutes=sum(i['duration_s'] for i in protocol['inputs'])/60
        inputs[folder.name]=dict(protocol_sha256=sha(folder/'protocol.json'),summary_sha256=sha(folder/'crossfit_summary.json'),validation_sha256=sha(folder/'validation.json'))
        if publication is not None:inputs[folder.name]['publication_validation_sha256']=sha(publication)
        for result in results:
            rows.append(dict(run=folder.name,cohort_videos=n,source_groups=len({i['source_group'] for i in protocol['inputs']}),policy=result.get('objective',result.get('policy')),
                             precision=result['precision'],recall=result['recall'],f1=result['f1'],f1_macro_video=result['f1_macro_video'],interval_miou=result['gt_matched_miou_macro_video'],symmetric_iou=result['symmetric_matched_iou_macro_video'],
                             fp_per_minute=result['fp']/minutes,n_pred=result['n_pred'],n_ref=result['n_ref'],configurations=validation.get('configurations',validation.get('candidate_configurations')),
                             saved_conditions=validation.get('conditions',validation.get('saved_prediction_records')),visual_review_recorded=(folder/'visual_review.md').exists(),
                             independent_iou_verified=(folder/'independent_interval_validation.json').exists(),report='../runs/'+folder.name+'/report.md',viewer='../runs/'+folder.name+('/inspection/timeline_viewer.html' if 'balanced_selection' in folder.name else '/timeline_viewer.html')))
    conditional=[];conditional_inputs={}
    analyses=['neighbor_ablation','bank_ablation','bank_ablation_fixed3','negative_pool_conditions','descriptor_conditions','encoder_conditions','family_conditions']
    for folder in folders:
        if folder.name not in inputs:continue
        for analysis in analyses:
            ap=folder/analysis
            if not (ap/'receipt.json').exists():continue
            receipt=json.loads((ap/'receipt.json').read_text(encoding='utf-8'))
            assert receipt['status']=='passed'
            conditional_inputs[folder.name+'/'+analysis]={name:sha(ap/name) for name in ['summary.json','receipt.json','independent_interval_validation.json']}
            if (ap/'inspection_exports.json').exists():conditional_inputs[folder.name+'/'+analysis]['inspection_exports.json']=sha(ap/'inspection_exports.json')
            for r in json.loads((ap/'summary.json').read_text(encoding='utf-8')):
                if r['policy'].startswith('all/' if analysis=='neighbor_ablation' else 'automatic/'):continue
                conditional.append(dict(run=folder.name,analysis=analysis,**r))
    if conditional:table(out/'conditional_policy_metrics.csv',conditional)
    table(out/'policy_metrics.csv',rows)
    plt.rcParams.update({'svg.fonttype':'none','svg.hashsalt':'S15P31E109-90-summary-v1','axes.spines.top':False,'axes.spines.right':False})
    fig,ax=plt.subplots(figsize=(10,7));palette=plt.get_cmap('tab20');full_runs=sorted({r['run'] for r in rows if r['cohort_videos']==32},key=lambda n:int(re.search(r'wave(\d+)',n)[1]))
    for index,run in enumerate(full_runs):
        subset=[r for r in rows if r['run']==run and r['cohort_videos']==32];color=palette(index%20);number=re.search(r'wave(\d+)',run)[1]
        for j,r in enumerate(subset):
            marker='o' if r['policy']=='boundary_f1' else '^' if r['policy']=='interval_iou' else 'x'
            ax.scatter(r['f1'],r['interval_miou'],color=color,marker=marker,s=55,alpha=.85,label='W'+number+' '+run.split('_',2)[-1] if j==0 else None)
    ax.axvline(.85,color='gray',ls='--');ax.axhline(.85,color='gray',ls='--');ax.set(xlim=(0,1),ylim=(0,1),xlabel='Boundary F1 (+/-1s, one-to-one)',ylabel='One-to-one GT interval mean IoU',title='Same 32 videos; main selection policies, development-exposed')
    ax.text(.02,.96,'Circle: F1 selection   Triangle: IoU selection   x: alternative policy',transform=ax.transAxes,va='top',fontsize=9)
    ax.legend(loc='lower right',fontsize=7,ncol=2);fig.tight_layout();fig.savefig(out/'same_cohort_tradeoff.svg',metadata={'Date':None});fig.savefig(out/'same_cohort_tradeoff.png',dpi=140);plt.close(fig)
    lines=['# 사람 분할 보존: 로컬 탐색 비교','','목표는 ±1초 일대일 경계 F1 85%와 일대일 구간 평균 IoU 85%다. 사람 구간을 병합하거나 경계를 옮기지 않았다. **각 행은 한 선택 정책의 실제 결과**다. 서로 다른 정책의 F1과 IoU를 한 설정처럼 합치지 않는다. 현재 코호트는 개발에 노출되었으며 독립 최종 평가가 아니다.','','유료 API 호출은 0회다. 로컬 CLIP·DINO의 실제 추론·재사용은 [이미지 특징 사용량](../feature_sets/20261020_local_clip_dino_2fps/usage_receipt.json), 동일 CLIP의 텍스트 66개 특징은 [별도 기록](../feature_sets/20261020_clip_action_text_v1/validation.json)에 있다. 수치 설정 수에는 같은 기준선·같은 예측이 반복될 수 있어 독립적인 방법/모델 수로 해석하지 않는다.','',
           '![같은 32편 정책의 실제 F1과 구간 IoU](same_cohort_tradeoff.svg)','']
    for cohort in [32,13]:
        lines += [f'## {cohort}편 코호트','', '영상 구성과 fold가 다른 코호트의 수치를 직접 비교하지 않는다. `boundary_f1`과 `interval_iou`는 학습 fold에서 설정을 선택한 목표이며 표시된 F1/IoU 정의 자체를 바꾸지 않았다.','','| 실행 / 선택 정책 | P | R | F1 | 영상 평균 구간 IoU | 대칭 IoU | FP/분 | 설정 | 근거 |','|---|---:|---:|---:|---:|---:|---:|---:|---|']
        for r in rows:
            if r['cohort_videos']!=cohort:continue
            number=re.search(r'wave(\d+)',r['run'])[1];proof='[보고서]('+r['report']+') / [원본 비교]('+r['viewer']+')'
            lines.append(f"| W{number} / {r['policy']} | {100*r['precision']:.1f}% | {100*r['recall']:.1f}% | {100*r['f1']:.1f}% | {100*r['interval_miou']:.1f}% | {100*r['symmetric_iou']:.1f}% | {r['fp_per_minute']:.2f} | {r['configurations']:,} | {proof} |")
    lines+=['','## 밀도와 실제 장면','','[밀도 균형의 회복·손실 검토](../runs/20261020_wave11_balanced_selection/visual_review.md)에서는 촘촘한 사람 분할을 유지한 채 선택 기준의 손익을 확인했다. [라벨 빈도·밀도별 전후 비교](../runs/20261020_wave6_state_activity_fusion/comparison_with_previous/report.md)도 보존했다. 빈도는 의미 클래스 통합이 아닌 정규화 문자열 빈도이며, 의미 라벨을 예측하지 않는 S1에서 클래스 precision/F1을 임의로 만들지 않았다.','','[입력 자르기 원본 감사](../runs/20261020_preprocessing_geometry_audit/report.md)와 각 실행의 `visual_review.md`에서 숫자가 맞아도 작업 의미를 검증한 것이 아닌 사례, 지속적인 움직임 중 단계 전환, 조리 대기 시작 누락을 기록했다. 사람의 새 검수와 에이전트 표본 검토는 구별한다.','']
    full=[r for r in rows if r['cohort_videos']==32]
    if full:
        best_f1=max(full,key=lambda r:r['f1']);best_iou=max(full,key=lambda r:r['interval_miou'])
        lines += [f"현재 완료된 32편 기본 선택 정책 중 관측 최고 F1은 {100*best_f1['f1']:.1f}% (`{best_f1['run']} / {best_f1['policy']}`), 최고 구간 IoU는 {100*best_iou['interval_miou']:.1f}% (`{best_iou['run']} / {best_iou['policy']}`)다. 이는 서로 다른 정책의 사후 관측이며 최종 독립 평가가 아니다. 85% 도달 여부를 이 구분 없이 합쳐 발표하지 않는다.",'']
    if conditional:
        lines += ['', '## Saved-condition analyses', '',
                  'These subordinate conditions reuse completed saved results; they are not new independent runs. Settings are selected on training folds. W35 activity-fusion families have unequal grids (144 versus432);their differences are not isolated equal-grid effects. Main automatic selection and restricted conditional policies are distinct. All current videos are development-exposed; choosing a promising condition here is not independent final confirmation.', '',
                  '| Saved condition / objective | P | R | F1 | Interval IoU | Symmetric IoU | Evidence |',
                  '|---|---:|---:|---:|---:|---:|---|']
        for r in conditional:
            link='../runs/'+r['run']+'/'+r['analysis']+'/report.md'
            lines.append(f"| {r['analysis']}/{r['policy']} | {r['precision']:.1%} | {r['recall']:.1%} | {r['f1']:.1%} | {r['gt_matched_miou_macro_video']:.1%} | {r['symmetric_matched_iou_macro_video']:.1%} | [condition comparison]({link}) |")
        best=max(conditional,key=lambda r:r['f1'])
        ap=HERE/'runs'/best['run']/best['analysis'];variant=best['policy'].rsplit('/',1)[0]
        exports=json.loads((ap/'inspection_exports.json').read_text(encoding='utf-8')) if (ap/'inspection_exports.json').exists() else {}
        inspection=ap/exports.get(variant,{}).get('directory',variant+'_inspection')
        view_link='../'+(inspection/'timeline_viewer.html').resolve().relative_to(HERE).as_posix() if (inspection/'timeline_viewer.html').exists() else '../runs/'+best['run']+'/'+best['analysis']+'/report.md'
        lines += ['',f"Observed conditional F1 maximum: {best['f1']:.1%} ({best['analysis']}/{best['policy']}). [Evidence and available original-video inspection]({view_link}). This does not meet85%. Read density and exact-string rarity slices alongside overall F1; no independent confirmation.",'']
        best_iou=max(conditional,key=lambda r:r['gt_matched_miou_macro_video'])
        iou_link='../runs/'+best_iou['run']+'/'+best_iou['analysis']+'/report.md'
        lines += ['',f"관찰된 조건부 구간 IoU 최고는{best_iou['gt_matched_miou_macro_video']:.2%} ({best_iou['policy']})이며,그 정책의 경계 F1은{best_iou['f1']:.2%}다. [같은 정책의 근거]({iou_link}). 다른 정책의 최고 F1과 하나의 설정처럼 묶지 않는다.85% 미달이며 반복 개발 자료의 관찰치다.",'']
    encoder_usage={}
    full=HERE/'feature_sets/20261020_dino_letterbox_2fps_attempt2'
    if (full/'publication_validation.json').exists():
        guard=json.loads((full/'publication_validation.json').read_text(encoding='utf-8'))
        assert guard['status']=='passed' and guard['completed_detector_benchmark'] is False
        assert all(sha(full/name)==value for name,value in guard['hashes'].items())
        usage=json.loads((full/'usage_receipt.json').read_text(encoding='utf-8'));assert usage['status']=='complete'
        encoder_usage[full.name]=dict(usage_sha256=sha(full/'usage_receipt.json'),publication_sha256=sha(full/'publication_validation.json'),usage=usage)
        lines+=['',f"상위 [전체 화면 동결 DINO 추출 사용량](../feature_sets/{full.name}/usage_receipt.json)은 새 letterbox 이미지{usage['new_letterbox_image_frames']:,}개와 기존 크롭 대조{usage['original_crop_control_image_frames']}개,총{usage['total_successful_image_frames']:,}이미지/{usage['batch_forward_calls']:,}배치 forward다. 유료 API는{usage['paid_api_calls']}회다. 요약·캐시 재사용 단계의 모델 호출0을 상위 추출의0으로 해석하지 않는다.",'']
    if pending:lines+=['아직 완료 검증이 없는 실행: '+', '.join(pending)+'. 결과 표에는 포함하지 않았다.','']
    if failed:
        lines+=['','## Preserved failed executions','','These stopped attempts are excluded from completed scores and listed separately from pending work. Their source/log history remains in Git.','']
        for failure in failed:lines.append('- ['+failure['run']+'](../runs/'+failure['run']+'/execution_failure.json): '+failure['exception_type']+' '+failure['message'])
    (out/'comparison.md').write_text('\n'.join(lines),encoding='utf-8');dump(out/'source_receipt.json',dict(created_utc=datetime.now(timezone.utc).isoformat(),source_sha256=sha(Path(__file__)),input_hashes=inputs,completed_runs=len(inputs),policy_rows=len(rows),conditional_policy_rows=len(conditional),conditional_input_hashes=conditional_inputs,pending=pending,failed_runs=failed,upstream_encoder_usage=encoder_usage,scope='Summary generation only;stopped failed executions are separate from pending and completed runs. Upstream encoder usage is separately linked.',model_calls=0,paid_calls=0))
    print(json.dumps(dict(completed_runs=len(inputs),policy_rows=len(rows),conditional_policy_rows=len(conditional),conditional_input_hashes=conditional_inputs,pending=pending,failed_runs=failed)),flush=True)


if __name__=='__main__':main()
