import csv,io,json,pathlib
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager
from scipy.optimize import linear_sum_assignment
from cache_scores import HERE,ROOT,OLD,core,fixed
from stage_decode import OUT

def main():
    _,split,receipts,audit=fixed.inputs(core.read(OLD/'config.yaml'));result=core.read(OUT/'results.json');f=core.read(OUT/'selection_freeze.json');v=core.read(OUT/'verification.json')
    assert v['status']=='passed'
    baseline=core.read(HERE/'runs/decode_v1/results.json')['baseline'];control=core.read(HERE/'runs/quota_free_v1/results.json')
    methods=[('종전 분당 4개',baseline),('기존 모델 + 고정 개수 제거',control),('새 구조 · 단계 보조학습 제외',result['ablation']),('새 구조 · 단계 구분 학습',result['stage'])]
    obs=core.read(HERE/'runs/baseline_audit/visual_observations.json')['records'];pred=core.read(OUT/'stage_test_predictions.json');transitions=[]
    for i in split['test']:
        cuts=np.array(next(r['times'] for r in pred if r['video_id']==i['id']));gt=i['bounds'];distance=abs(cuts[:,None]-gt[None,:]);a,b=linear_sum_assignment(np.where(distance<=1,distance/2/(max(distance.shape)+1),1))
        good=[(j,k) for j,k in zip(a,b) if distance[j,k]<=1];matchedgt={k for j,k in good};matchedpred={j for j,k in good}
        for case in [r for r in obs if r['video_id']==i['id']]:
            near=float(np.min(abs(cuts-case['time_s']))) if len(cuts) else None
            recovered=any(abs(gt[k]-case['time_s'])<1e-6 for k in matchedgt) if case['kind']=='FN' else None
            transitions.append(dict(case_id=case['case_id'],kind=case['kind'],category=case['category'],video_id=i['id'],time_s=case['time_s'],nearest_new_cut_distance_s=near,old_fn_now_matched=recovered,
                same_time_cut_present_within1s=near is not None and near<=1,note='Canonical maximum-cardinality/minimum-error match; old assignment ambiguity remains relevant. Presence near an old FP is not a newly scored FP label.'))
    core.dump(OUT/'old_error_followup.json',transitions)
    lines=['# 분당 고정 개수 제거와 같은 단계/전환 구분 학습','',
        '**변경 구현·재시험 완료. 분당 4개 채우기·최소/최대 출력 수가 없는 새 추론기를 제공한다. 그러나 종전보다 과검출은 줄고 재현율도 낮아져 동시 성능 목표는 미달이다.**','',
        '훈련22/검증4/테스트6, seed104/205/306/407/508 평균, 기존 reviewed:true 구간만 사용. 기존116과 이전121 run/라벨/검수 체크는 불변이다. 테스트는 이미 개발에 노출됐다.','',
        '## 바뀐 학습','',
        '- 기존 경계 분류와 별도로 앞뒤1·4·8초가 같은 사람 구간인지 다른 구간인지 구분하는 보조 과제와 구간 내 표현을 가깝게 만드는 손실을 추가했다. 조리 라벨 이름을 맞히는 분류기는 아니다.',
        '- 경계에서2초 이상 떨어진 같은 구간 안의 큰 시각 변화(영상별 Gemma 차분 상위25%)를 hard negative로 강조했다. 이는 반복 동작을 학습하기 위한 대리 기준이며 젓기/담기 동작명을 새로 사람이 라벨링했다는 뜻은 아니다.',
        '- 경계 전용·보조학습·보조학습 강화의3설정×5seed×400updates=15새모델,총6000updates. 모든 설정은 같은 구조·seed·crop 순서 규칙을 사용했다.',
        '- 최종 검출 규칙은 stage_v1 테스트 결과가 생성되기 전에 별도 동결했다. 인접한 경계도 고려하도록 최고점·임계값 초과점·고득점 구간 양끝의 유한 후보를 검증에서만 비교했다. 최종 모델은 검증 FP<46 중 TP 최대→FP 최소→고정 순서로 선택했다.',
        '- 점수 기준을 통과한 후보만 출력한다. 0개 출력이 가능하다. 영상 길이로 경계 수를 계산하거나 부족한 경계를 채우지 않는다. 최소 간격은 개수 할당이 아닌 중복 억제다.','',
        '## 결과: ±1초 일대일 매칭','',
        '| 방법 | 검증 재현율 | 검증 FP | 테스트 출력 | 테스트 찾음 | 테스트 놓침 | 테스트 재현율 | 테스트 FP |','|---|---:|---:|---:|---:|---:|---:|---:|']
    for name,r in methods:
        a=r['validation']['1'];b=r['test']['1'];lines.append(f"| {name} | {a['recall']:.2%} | {a['fp']} | {b['tp']+b['fp']} | {b['tp']} | {b['fn']} | {b['recall']:.2%} | {b['fp']} |")
    lines+=['','모든 행은 각 조건의 검증 선택 결과다. 서로 다른 출력 수·임계값을 가진 행이므로 보조학습만의 고립된 인과 효과로 해석하지 않는다. 단계 학습을 뺀 비교 모델보다 재현율은 높지만 과검출도 많다. 종전 고정 개수 모델보다 재현율이 좋아졌다는 주장은 할 수 없다.','',
        '선택 설정: `'+json.dumps(f['selected'],ensure_ascii=False)+'`. 출력82개/TP23/FP59/FN23. ±3초 TP30/FP52, ±5초 TP31/FP51. 기존 ±1초 TP29/FP72/FN17과 비교하면 FP13개 감소, TP6개 감소다.','',
        '## 라벨 없는 추론','',
        '새 진입점은 `predict_stage.py`다. 저장된1fps Gemma NPZ의 frames/timestamps와 영상 길이만 받고 라벨·분할·정답 개수는 받지 않는다. 모델 묶음은 이 폴더의 model_bundle.json이며 선택된5개 체크포인트 SHA와 검출 규칙을 고정했다.','',
        '```powershell','C:/Users/SSAFY/miniforge3/envs/computer_vision/python.exe experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/predict_stage.py --features <Gemma_NPZ_절대경로> --duration <영상_길이_초> --output <새_JSON_절대경로>','```','',
        '기존 분당4개 코드는 과거 실험 재현용으로 보존했다. 새 진입점은 기본적으로 stage 학습 모델과 변수 개수 규칙을 사용한다. 팀 서비스 전체를 배포·교체한 것은 아니다.','',
        '## 검증·보존','',f"- 선택 모델·비교 모델의 점수 {v['arrays_bitwise']}배열 bitwise 재현, 독립 그래프 {v['independent_graph_rows']}매칭, 검증 그리드 {v['validation_rows_recomputed']}행 재계산 PASS.",
        f"- 같은/다른 구간 타깃 {v['pair_targets_independently_checked']}개를 CSV 구간으로 독립 재확인. train-only 정규화 exact. 라벨 없는 추론 테스트6편 모두 동일 예측. 0개·1개 출력 및 영상 길이를 바꿔도 개수를 채우지 않는 계약3개 검사 PASS.",
        '- `protocol.json`, `selection_freeze.json`, `model_bundle.json`, `verification.json`, `old_error_followup.json`: 전체 근거. 기존89오류의 새예측 근접도와 원래FN의 복구 여부를 기록했으나 오래된FP시각에 예측이 남았다는 사실을 새FP 판정과 혼동하지 않는다.',
        '- 원본·라벨·reviewed 플래그 변경0, 인코더 추론·유료API·다운로드0. 로컬 미커밋·원격 미공유.',
        '- 구현 요구는 반영했으나 재현율 상승·과검출 감소 동시 목표는 남아 있다. Jira S15P31E109-121은 진행 중으로 유지한다.']
    (OUT/'report.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    font=HERE.parent/'20261020_S15P31E109-105_s1_cross_benchmark/validation/PretendardVariable.ttf';font_manager.fontManager.addfont(str(font));plt.rcParams['font.family']=font_manager.FontProperties(fname=str(font)).get_name()
    fig,ax=plt.subplots(figsize=(10,4.5),layout='constrained');names=[n for n,r in methods];x=np.arange(4)
    for shift,key,label,color in [(-.25,'tp','찾음','#167d8d'),(0,'fp','불필요','#dc8543'),(.25,'fn','놓침','#ba4f64')]:
        bars=ax.bar(x+shift,[r['test']['1'][key] for n,r in methods],.23,label=label,color=color);ax.bar_label(bars,padding=3)
    ax.set_xticks(x,names,rotation=12,ha='right');ax.set_ylabel('경계 수');ax.set_ylim(0,85);ax.set_title('분당 고정 개수 제거 · 테스트6편 / 정답46개 / ±1초');ax.legend();fig.savefig(OUT/'comparison.png',dpi=160);plt.close(fig)
    index=ROOT/'experiments/index.csv';before=index.read_bytes();reader=csv.DictReader(io.StringIO(before.decode('utf-8-sig')));fields=reader.fieldnames;rows=list(reader)
    for row in rows:
        if row['id']==HERE.name:
            row['report_path']=(OUT/'report.md').relative_to(ROOT).as_posix();row['notes']+=';followup15models6000updates;noquotaStageTP23FP59FN23;defaultLabelFreeCLI;simultaneousgoalunmet;seeStageDecodeV2';row['status']='in_progress'
    buffer=io.StringIO(newline='');writer=csv.DictWriter(buffer,fieldnames=fields,lineterminator='\r\n');writer.writeheader();writer.writerows(rows);index.write_bytes((b'\xef\xbb\xbf' if before.startswith(b'\xef\xbb\xbf') else b'')+buffer.getvalue().encode('utf-8'))
    after=list(csv.DictReader(io.StringIO(index.read_text(encoding='utf-8-sig'))));original=list(csv.DictReader(io.StringIO(before.decode('utf-8-sig'))))
    assert len(after)==len(original)
    for a,b in zip(original,after):
        if a['id']!=HERE.name:assert a==b
    core.dump(OUT/'completion.json',dict(at=core.now(),status='requested_changes_implemented_and_tested_performance_goal_unmet',new_models=15,updates=6000,no_fixed_count=True,
        results=result,verification_sha256=core.sha(OUT/'verification.json'),report_sha256=core.sha(OUT/'report.md'),index_before_sha256=__import__('hashlib').sha256(before).hexdigest(),index_after_sha256=core.sha(index),other_index_rows_preserved=True,paid_calls=0))
    print('REPORT COMPLETE',flush=True)

if __name__=='__main__':main()
