import csv,io,json,hashlib
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager
from cache_scores import HERE,ROOT,OLD,core,fixed
from context_gate import OUT
from lost_audit import matching

def main():
    verification=core.read(OUT/'verification.json');assert verification['status']=='passed'
    _,split,receipts,audit=fixed.inputs(core.read(OLD/'config.yaml'));result=core.read(OUT/'results.json');chosen=core.read(OUT/'selection_freeze.json')['selected'];pred=core.read(OUT/'test_predictions.json');cases=core.read(HERE/'runs/lost_audit_v1/cases.json');props=core.read(OUT/'proposals.json');prob=np.load(OUT/'selected_prob.npz');follow=[]
    for c in cases:
        i=next(i for i in split['test'] if i['id']==c['video_id']);r=next(r for r in pred if r['video_id']==i['id']);pairs=matching(r['times'],i['bounds']);recovered=any(abs(i['bounds'][k]-c['time_s'])<1e-9 for j,k in pairs)
        near=[dict(t_s=t,gate_probability=float(prob[i['id']][j])) for j,t in enumerate(props[i['id']]) if abs(t-c['time_s'])<=1+1e-9]
        follow.append(dict(case_id=c['case_id'],video_id=i['id'],time_s=c['time_s'],old_stage_failure=c['reason'],recovered=recovered,near_proposals=near,
            residual_reason=None if recovered else ('proposal_missing' if not near else 'context_gate_rejected'),assignment_ambiguous=c['new_assignment_ambiguous']))
    core.dump(OUT/'regression_followup.json',follow);assert sum(r['recovered'] for r in follow)==5
    baseline=core.read(HERE/'runs/decode_v1/results.json')['baseline'];previous=core.read(HERE/'runs/stage_decode_v2/results.json')['stage']
    trials=[('기존 분당4개',baseline),('직전 단계모델',previous)]
    for label,folder in [('최고점 복구','recovery_v1'),('밀집후보 복구','recovery_dense_v2'),('재현 보존 결합','recovery_preserve_v3'),('이벤트 압축','recovery_compact_v4')]:trials.append((label,core.read(HERE/'runs'/folder/'results.json')))
    trials.append(('문맥 판별 추가 · 최종',result))
    lines=['# 기존 TP 누락 원인 분석과 재현율 복구','',
        '**현재 개발 테스트6편에서 요청한 수치 목표를 달성했다. ±1초 재현율63.04→65.22%, 과검출72→65개, 누락17→16개.** 기존29개 중25개를 유지하고 이전에 못 찾던5개를 찾아 총30개다. 기존 경계를 모두 복구한 결과는 아니다.','',
        '[Jira S15P31E109-121](https://ssafy.atlassian.net/browse/S15P31E109-121). 로컬 미커밋·원격 미공유. 이6편은 앞선 오류 분석과 후속 실험 설계에 노출된 개발 자료다. 독립적인 최종 일반화 성능을 입증했다는 의미는 아니다.','',
        '## 기존에는 찾았는데 새 모델이 놓친 이유','',
        '기존TP29 중20유지·9누락, 새3획득으로 직전 모델의TP23이 됐다. 원본9맥락63프레임을 직접 확인하고 점수/후처리 경로를 추적했다. 전체 영상 재생이나 새 사람 재검수가 아닌 원본 샘플 프레임 관찰이다.','',
        '- 3개는 점수가 충분했지만 3초 간격 억제로 탈락했다. 예: 채소 투입22.5초는 새 결합 점수0.566인데21초 예측 때문에22초 후보를 버렸다.',
        '- 1개는 고득점 구간의 양끝만 남기는 규칙이 내부 경계를 지웠다. 계란 투입5.5초는 점수0.754인데4초와8초만 남았다.',
        '- 4개는 새 boundary 모델 자체의 점수가 낮았다. 조미·마무리·서빙 시작과 명확한 시각 단서의 시점 차이가 관찰됐으나 신경망 내부 인과 원인을 확정하지 않는다.',
        '- 1개는 양파 투입41초와 조리 시작42초가 예측 하나에 경쟁했다. 동률 최대 매칭에 따라 특정 정답의 누락이 교환될 수 있다. 집계TP/FP/FN은 불변이다.',
        '- pair 점수 결합만으로 임계값 아래로 떨어진 경우는0개였다. 보조학습 자체가 모든 누락의 원인이라고 단정하지 않는다.','',
        f"![계란 투입 경계를 후처리가 삭제한 사례]({(HERE/'runs/lost_audit_v1/images/L03.jpg').as_posix()})",'',
        '[9개 원본 영상 관찰과 전체OID·라벨 경로](../lost_audit_v1/report.md) · `regression_followup.json`에 복구/잔여 원인을 기록했다.','',
        '## 실제로 바꾼 방식','',
        '1. 기존5seed TCN의 위치를 우선 후보로 보존하고, 단계 구분 모델5seed가 추가 후보를 제안하도록 결합했다. 후보를 만들 때도 분당 고정 개수나 최소 개수를 채우지 않는다.',
        '2. 검증에서 기존에 맞히던42개를 모두 보존하는 조건을 먼저 걸고 과검출을 최소화했다. 검증FP<46 제한을 동시에 걸면 보존이 불가능해, 재현 보존을 우선하는 선택으로 분리했다.',
        '3. 후보마다 앞뒤1·2·4·8·16초의 Gemma 평균 차이, 구간 내부 변화량, 두 값의 비율, 코사인 유사도·움직임 통계를 계산했다. 구간 내부 움직임과 구간 사이 지속적인 변화를 구분하는40개 수치다.',
        '4. 훈련22편의 후보가 검수된 정답 경계±1초인지로 ExtraTrees 판별기를 학습했다. 트리128개, leaf4/12/32·깊이4/무제한·신경망점수 특징 포함/제외의12설정×5seed=60개 소형 모델을 학습했다. 선택된 모델은 신경망점수 특징을 넣지 않은40차원, leaf4, 깊이무제한의5seed 평균이다. 기준0.15 아래 후보만 제거한다.',
        '라벨 이름 분류를 추가하지 않았다. train22에서만 판별기를 학습하고 val4에서만 설정/기준을 고른 뒤 선택 해시를 고정해 test6을 평가했다. 정답이나 라벨 경로가 새 추론기의 입력으로 들어가지 않는다.','',
        '## 같은 22/4/6 분할 · 테스트 ±1초','',
        '| 방법 | 찾음 | 놓침 | 불필요한 경계 | 재현율 |','|---|---:|---:|---:|---:|']
    for name,r in trials:
        t=r['test']['1'];lines.append(f"| {name} | {t['tp']} | {t['fn']} | {t['fp']} | {t['recall']:.2%} |")
    lines+=['','실패한 복구·압축 실험도 보존했다. 최종 방법은 검증에서 선택됐으며 위 테스트 표를 기준으로 다른 설정을 고르지 않았다. 다만 각 후속 실험 착상에는 앞선 실패와 원본 테스트 관찰이 반영돼 개발 노출 평가로 한정한다.','',
        '**검증에서도 모든 지표가 함께 좋아진 것은 아니다.** 기존 검증TP42/FP46/재현율50.00%에서 최종TP61/FP57/재현율72.62%로, 검증의 과검출은11개 늘었다. 기존42개 정답의 보존과 추가 검출을 우선한 결과다. 테스트에서의 두 목표 달성을 일반적인 우월성으로 확대하지 않는다.','',
        '## 누락됐던9개의 복구 상태','',
        '| 사례 | 영상ID | 정답시각 | 원래 탈락 경로 | 최종 |','|---|---|---:|---|---|']
    for r in follow:lines.append(f"| {r['case_id']} | {r['video_id']} | {r['time_s']:.3f} | {r['old_stage_failure']} | {'복구' if r['recovered'] else '미복구: '+r['residual_reason']} |")
    lines+=['','9개 중5개를 복구했고4개는 남았다. 잔여 중3개(L04/L07/L09)는 후보 생성에서 탈락했고,1개(L08)는 문맥 판별 점수0.106으로 기준0.15에 못 미쳤다. L05는 인접41/42초 할당 모호성이 있으므로 개별 복구 표시는 canonical 최소 시간오차 매칭 기준이다.','',
        '## 재현·사용','',
        '새 기본 진입점: `predict_context.py`. Gemma NPZ frames/timestamps, 영상길이, 출력경로만 받는다. 모델 묶음은 `model_bundle.json`이다. 기존5개 TCN·단계5개 TCN·선택된5개 문맥 판별기를 사용하며 새 인코더 추론은 없다.','',
        '```powershell','C:/Users/SSAFY/miniforge3/envs/computer_vision/python.exe experiments/boundary_detection/20261021_S15P31E109-121_gemma_error_improvement/predict_context.py --features <Gemma_NPZ_절대경로> --duration <영상길이_초> --output <새_JSON_절대경로>','```','',
        f"독립 검증 PASS: 선택 판별기5개를 train22에서 다시 학습해 {verification['probability_arrays_verified_atol1e15']}개 확률 배열을 절대오차1e-15로 재현했다. 검증 그리드216행 재계산, 독립 그래프96영상-오차 매칭, 라벨 없는 원본 캐시 추론6편 exact. 앞선 복구4실험은 별도384그래프 매칭·780검증 샘플 확인을 통과했다.",
        '원본 라벨·reviewed 플래그·기존116/121 run 불변. 새 딥러닝 학습0, 소형 트리모델60개. 유료API·인코더추론·다운로드0. 실험용 새 추론기를 제공했으며 팀 서비스 배포나 Git push는 하지 않았다.']
    (OUT/'report.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    font=HERE.parent/'20261020_S15P31E109-105_s1_cross_benchmark/validation/PretendardVariable.ttf';font_manager.fontManager.addfont(str(font));plt.rcParams['font.family']=font_manager.FontProperties(fname=str(font)).get_name()
    figure,ax=plt.subplots(figsize=(9,4),layout='constrained');short=[trials[0],trials[1],trials[-1]];x=np.arange(3)
    for dx,key,label,color in [(-.25,'tp','찾음','#167d8d'),(0,'fp','불필요','#dc8543'),(.25,'fn','놓침','#ba4f64')]:
        bars=ax.bar(x+dx,[r['test']['1'][key] for n,r in short],.23,label=label,color=color);ax.bar_label(bars,padding=3)
    ax.set_xticks(x,[n for n,r in short]);ax.set_ylim(0,85);ax.set_ylabel('경계 수');ax.set_title('개발 테스트6편 · 정답46개 · ±1초');ax.legend();figure.savefig(OUT/'comparison.png',dpi=160);plt.close(figure)
    index=ROOT/'experiments/index.csv';before=index.read_bytes();reader=csv.DictReader(io.StringIO(before.decode('utf-8-sig')));fields=reader.fieldnames;records=list(reader);prior=[dict(r) for r in records]
    for r in records:
        if r['id']==HERE.name:r['status']='completed';r['report_path']=(OUT/'report.md').relative_to(ROOT).as_posix();r['notes']+=';recoveryContextV5TP30FP65FN16recall65.22;old9regressions5recovered4remain;60smallgateModels;valFP46to57;exposedTestTargetMet;localUncommitted'
    buffer=io.StringIO(newline='');writer=csv.DictWriter(buffer,fieldnames=fields,lineterminator='\r\n');writer.writeheader();writer.writerows(records);index.write_bytes((b'\xef\xbb\xbf' if before.startswith(b'\xef\xbb\xbf') else b'')+buffer.getvalue().encode('utf-8'))
    after=list(csv.DictReader(io.StringIO(index.read_text(encoding='utf-8-sig'))));assert len(after)==len(prior)
    for a,b in zip(prior,after):
        if a['id']!=HERE.name:assert a==b
    t=result['test']['1'];assert t['tp']>=29 and t['fp']<72
    core.dump(OUT/'completion.json',dict(at=core.now(),status='implemented_and_verified_target_attained_on_exposed_test',test=t,original_tp=29,original_fp=72,regressions_recovered=5,regressions_remaining=4,new_gate_models=60,
        verification_sha256=core.sha(OUT/'verification.json'),report_sha256=core.sha(OUT/'report.md'),index_previous_sha256=hashlib.sha256(before).hexdigest(),index_after_sha256=core.sha(index),other_index_rows_preserved=True,paid_calls=0))
    print('FINAL REPORT COMPLETE',flush=True)

if __name__=='__main__':main()
