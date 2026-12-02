"""Build a concise Korean result report from saved, validated measurements."""
import argparse
import json
from pathlib import Path
from analyze import read_csv
from run import sha,dump,HERE


NAMES={
    'uniform':'균일 간격','random_seeded':'무작위(seed 고정)','gray_adjacent':'인접 흑백 차분',
    'hsv_full':'전체 HSV 차분','hsv_center_proxy':'중앙 타원 HSV 차분','hsv_tw5':'HSV 앞뒤 5초',
    'lab_tw5':'Lab 앞뒤 5초','lab_center_tw5':'중앙 Lab 앞뒤 5초','feature_color':'중앙 색 특징',
    'feature_texture':'중앙 질감 특징','feature_shape':'중앙 형태 특징','feature_motion':'중앙 움직임 특징',
    'feature_fusion':'중앙 특징 순위 결합','entry_proxy':'진입 근사','entry_x_persistence':'진입×지속 근사',
    'pmsc_full_w5':'PMSC 전체 5초','pmsc_color_w5':'PMSC 색 5초','pmsc_full_no_persistence':'PMSC 지속항 제거',
    'pmsc_full_w3':'PMSC 전체 3초','pmsc_full_w8':'PMSC 전체 8초','abd_style_lab':'ABD-style Lab 근사',
    'foote_style_lab':'Foote-style Lab 근사','pelt_fixed_grid':'PELT 고정 벌점 합집합'}


def pct(x):return f'{100*float(x):.1f}%'


def build(out):
    validation=json.loads((out/'validation.json').read_text(encoding='utf-8'))
    independent=json.loads((out/'independent_validation.json').read_text(encoding='utf-8'))
    assert validation['status']==independent['status']=='passed'
    analysis=json.loads((out/'analysis_summary.json').read_text(encoding='utf-8'))
    rank=analysis['primary_ranking']; full_count=max(int(r['n_pred']) for r in rank)
    best=next(r for r in rank if int(r['n_pred'])==full_count)
    unif=next(r for r in rank if r['method']=='uniform')
    ctrl=read_csv(out/'same_count_controls.csv')
    strata=read_csv(out/'stratified_recall.csv')
    sensitivity=read_csv(out/'stratified_tolerance_sensitivity.csv')
    dense=read_csv(out/'dense_prediction_stress.csv')
    labels=read_csv(out/'label_distribution.csv')
    seg=read_csv(out/'unlabelled_segment_summary.csv')
    aggregate=read_csv(out/'aggregate_scores.csv')
    primary=best['method']; bc=next(r for r in ctrl if r['method']==primary and r['budget_per_minute']=='6')
    pelt=next(r for r in rank if r['method']=='pelt_fixed_grid')
    paired=next(r for r in analysis['paired_differences'] if r['method']==primary)
    adaptive=next(r for r in aggregate if r['method']==primary and r['budget_per_minute']=='6' and r['tolerance_s']=='adaptive')
    protocol=json.loads((out/'protocol.json').read_text(encoding='utf-8'))
    text=[
        '# 검수 라벨을 정답으로 가정한 경계 검출 벤치마크 결과',
        '',
        f"작성 기준 실행: `{out.name}` · 시작 UTC: `{protocol['created_utc']}` · 코드 기준 Git: `{protocol['git_base_commit'][:12]}` + 실제 실행 파일 SHA256. 미커밋 코드로 수행했으며 기준 Git SHA를 실행 코드 커밋으로 주장하지 않는다.",
        '',
        f"**{validation['videos']}편·{validation['segments']}구간·{validation['boundaries']}경계·{validation['minutes']:.2f}분에서 비모델 {validation['methods']}방법을 비교했다.** 원본·라벨·검수 JSON·audit 해시를 확인했고, 기존 특징 {validation['reused_feature_caches']}개를 재사용하고 {validation['new_feature_caches']}개를 새로 추출했다. 모델/API 호출은 0회다. 입력은 사용자 요청에 따라 정답으로 가정한 개인 검수본이며, 새로운 검수나 팀 합의가 아니다.",
        '',
        '## 1. 무엇을 비교했고 어떤 결과인가',
        '',
        '기본 운영점은 결과를 보기 전에 고정한 **분당 6개 후보·±1초·일대일 매칭**이다. 모든 구간 경계를 보존한다. 동일 문구 연속 분할 6개를 제외한 413개 경계의 보조 표도 별도로 저장했다. 매칭되지 않은 중복/추가 예측은 오탐으로 센다. 32편 전체가 개발에 노출된 자료이므로 아래 순위는 독립 최종 테스트 우승 순위가 아니다.',
        '',
        f"요청 예산을 모두 사용한 방법 중 최고 관측 F1은 **{NAMES.get(primary,primary)}**: precision **{pct(best['precision'])}**, recall **{pct(best['recall'])}**, F1 **{pct(best['f1'])}**이다. 원본 그룹 bootstrap F1 95% 구간은 {pct(best['f1_cluster_ci_low'])}–{pct(best['f1_cluster_ci_high'])}다. 균일의 F1은 {pct(unif['f1'])}이며, 두 방법 차이의 paired 구간은 {100*float(paired['paired_delta_f1_ci_low']):+.1f}–{100*float(paired['paired_delta_f1_ci_high']):+.1f}%p다. 이 비교는 관측된 결과이며 사후 선택된 최고 방법의 선택 편향을 제거한 추정이 아니다.",
        '',
        f"PELT는 후보 집합이 부족해 요청 예산보다 적은 **{pelt['n_pred']}개**만 출력했고, HSV는 **{best['n_pred']}개**를 출력했다. PELT의 F1 **{pct(pelt['f1'])}**은 거의 같지만 recall은 **{pct(pelt['recall'])}**, FP/분은 **{float(pelt['fp_per_minute']):.2f}**로 HSV와 다르다. 예산 상한은 같아도 실제 출력 개수는 다르므로 같은 개수의 예측을 비교했다고 주장하지 않는다. 두 방식은 서로 다른 누락/오탐 운영점이며 F1 한 값으로 우열을 확정하지 않는다.",
        '',
        '| 방법 | 실제 후보 수 | Precision | Recall | F1 | 영상 macro F1 | 라벨 macro 경계 recall | FP/분 |',
        '|---|---:|---:|---:|---:|---:|---:|---:|']
    for r in rank:
        text.append(f"| {NAMES.get(r['method'],r['method'])} | {r['n_pred']} | {pct(r['precision'])} | {pct(r['recall'])} | {pct(r['f1'])} | {pct(r['f1_macro_video'])} | {pct(r['label_macro_boundary_recall'])} | {float(r['fp_per_minute']):.2f} |")
    text += ['',f"같은 실제 후보 수를 맞춘 무작위 100회 기준 F1 평균은 {pct(bc['random_same_count_mean_f1'])}, 무작위 위치 변동 범위(2.5–97.5백분위)는 {pct(bc['random_same_count_p025_f1'])}–{pct(bc['random_same_count_p975_f1'])}다. 최고 관측 방법의 향상은 {100*float(bc['f1_lift_over_random']):+.1f}%p다. 이는 데이터 일반화 신뢰구간과 다르다.",
             '',f"인접한 두 구간 중 짧은 길이의 10%와 1초 중 작은 값을 허용하는 상대 오차 조건에서는 같은 방법의 P/R/F1이 {pct(adaptive['precision'])}/{pct(adaptive['recall'])}/{pct(adaptive['f1'])}다. 10%는 이번 진단 설정이며 로봇 요구에서 확정한 기준이 아니다.",
             '', '![후보 예산별 경계 F1](figures/budget_f1.svg)',
             '', '## 2. 행동 빈도와 촘촘한 라벨링의 경향', '',
             f"문구를 대소문자·공백만 정규화하면 **{validation['exact_normalized_labels']}종, 그중 singleton {validation['singleton_labels']}종**이다. 동의어·재료명까지 묶은 행동 종류 수가 아니다. 정답 경계에 incoming label이 있는 종류만 label-macro recall의 분모로 사용한다. 영상 첫 구간은 빈도 통계에는 포함하지만 시작 경계 정답에는 포함하지 않는다.",
             '', f"다음은 최고 관측 방법 `{primary}`의 층화 결과다. 각 층의 경계 수를 함께 제시하고, 동일 원본·요리·작성자·영상 구성과 혼재한 연관성으로 해석한다.",
             '', '| 구분 | 층 | 경계 수 | 포착 수 | Recall | 층 내 label-macro recall |',
             '|---|---|---:|---:|---:|---:|']
    for r in strata:
        if r['method']==primary and r['axis']!='author':
            text.append(f"| {r['axis']} | {r['stratum']} | {r['boundaries']} | {r['hits']} | {pct(r['recall'])} | {pct(r['label_macro_recall'])} |")
    freq={r['stratum']:r for r in strata if r['method']==primary and r['axis']=='frequency_stratum'}
    short={r['tolerance_s']:r for r in sensitivity if r['method']==primary and r['axis']=='duration_stratum' and r['stratum']=='<=2s'}
    text += ['', f"이 코호트에서 흔한 문구의 경계 recall은 {pct(freq['frequent']['recall'])}, 2–4회 문구는 {pct(freq['few']['recall'])}, 1회 문구는 {pct(freq['singleton']['recall'])}다. 따라서 **흔한 라벨이 언제나 더 쉬워 전체 점수를 끌어올렸다는 설명은 이번 HSV 결과에서는 관측되지 않았다.** 시각 변화 크기·요리·작성 스타일 등과 혼재하므로 빈도가 성능을 낮췄다는 인과 결론도 내리지 않는다.",
             '', f"**짧은 구간에서는 허용 오차의 영향이 크다.** 2초 이하 구간으로 들어가는 경계 48개의 recall은 ±1초에서 {pct(short['1']['recall'])}, ±0.5초에서 {pct(short['0.5']['recall'])}, 상대 허용 오차에서 {pct(short['adaptive']['recall'])}다. 넓은 고정 오차로 높은 recall을 얻는 것과 로봇에 필요한 정밀한 시작 시각을 맞히는 것을 구분해야 한다. 다만 상대 오차가 2fps의 시각 해상도보다 작은 경우도 포함하므로 이 결과는 허용 오차와 추출 해상도를 함께 정해야 한다는 진단이다."]
    text += ['',f"이 방법의 전체 micro recall은 {pct(best['recall'])}, 종류별 경계 recall을 동일 가중한 값은 {pct(best['label_macro_boundary_recall'])}다. 두 값은 서로 다른 질문에 답한다. weighted F1만 추가하면 흔한 종류가 점수를 지배하는 문제를 해결하지 못한다. macro도 singleton의 우연한 0/1에 민감하므로 종류별 support·원본 그룹 수를 함께 제시해야 한다.",
             '', '![라벨의 긴 꼬리 분포](figures/label_long_tail.svg)',
             '', '## 3. 촘촘하게 예측하면 recall이 쉽게 높아지는가', '',
             '아래는 **시각 특징을 전혀 사용하지 않는 균일 경계 예측**이다. 정답 419개를 그대로 두고 예측 개수만 늘렸다. 동일 정답 한 개에 여러 예측을 맞힌 것으로 세지 않았다.',
             '', '| 균일 후보/분 | Precision | Recall | F1 | 예측/정답 개수 |',
             '|---:|---:|---:|---:|---:|']
    for r in dense:
        if r['synthetic_refinement']=='1':
            text.append(f"| {r['candidates_per_minute']} | {pct(r['precision'])} | {pct(r['recall'])} | {pct(r['f1'])} | {int(r['n_pred'])/int(r['n_ref']):.1f}배 |")
    text += ['', '**recall만으로 평가하면 촘촘한 균일 예측도 좋아 보일 수 있다.** 일대일 F1은 남는 예측을 벌점화하고, 같은 실제 예측 수 기준선 대비 향상은 단순 밀도 효과를 분리한다. 정답 자체의 밀도가 달라지면 F1의 과제 난도도 달라지므로 고정 라벨 버전·예산·허용 오차를 지켜야 한다.',
             '', '**정답을 촘촘히 만드는 것과 예측을 촘촘히 내는 것은 구분해야 한다.** 후보 K개·정답 N개에서 일대일 recall은 최대 `min(1,K/N)`이다. 후보 수를 고정한 채 정답을 더 잘게 나누면 recall 상한이 오히려 낮아진다. 반대로 예측 K를 늘릴수록 precision 상한 `min(1,N/K)`는 낮아진다. 흔한 종류가 micro 집계를 지배하는 현상은 별도의 집계 문제다.',
             '', '![예측 밀도와 불균형 진단](figures/density_and_imbalance.svg)',
             '', '## 4. 로봇 학습을 위해 어떻게 쓰면 좋은가', '',
             '- **촘촘한 관측과 행동 경계를 분리한다.** 로봇 상태/궤적 학습용 프레임은 높은 빈도로 기록하되 매 프레임을 새 행동 시작이라고 선언하지 않는다. 작은 반복 동작이 실제 학습 목표라면 부모 행동과 연결한 하위 동작 정답으로 정의하고 각각의 해상도로 평가한다.',
             '- **빈도와 중요도를 구분한다.** 흔한 젓기·가열도 충분히 학습시키고 드문 투입·화력 변경·위험 동작에는 별도 최소 recall과 표본 확보를 둔다. 상관된 인접 프레임 수를 독립 학습 사례 수로 세지 않는다. 실제 운영 빈도의 평가와 행동 종류 균형 평가를 함께 유지한다.',
             '- **운영점은 비용 제한으로 고른다.** 같은 후보/추론 예산에서 recall·F1을 비교하거나 FP/분 제한 내 recall을 사용한다. 허용 오탐과 누락 비용은 로봇 요구에서 정한다. F2는 누락을 더 중시하는 보조 지표지만 잘못된 동작 개시 비용을 자동으로 해결하지 않는다.',
             '- **의미 예측까지 붙으면 macro F1·종류별 recall·segmental F1@10/25/50·edit score를 추가한다.** 연속 행동의 과분할과 순서 오류를 확인하고, 실제 로봇에서는 작업 성공률·잘못된 동작 개시·중요 이벤트 누락·지연을 별도로 검증한다.',
             '', '## 5. 해석의 경계와 검증', '',
             f"경계 결과 {independent['independently_checked_conditions']:,}조건과 합산 {independent['aggregate_rows']}행을 실행기의 Hungarian 알고리즘과 다른 sparse 최대 이분 매칭으로 독립 검산했다. 매칭 기본 테스트 6개, 입력 해시·라벨 불변·중복 예측·TP 상한 검사도 통과했다.",
             '', '원본 그룹 22개 단위 bootstrap을 사용했다. 불명확한 촬영 관계와 관측된 최고 방법의 선택 편향은 남는다. 데이터 전체에서 파라미터를 추가 튜닝하거나 독립 최종 평가를 수행한 것으로 주장하지 않는다. 오프라인 양방향 창과 2fps 특징을 사용하며 전프레임 디코딩 시간·로컬 계산 자원을 포함한다. 운영 로봇의 온라인 지연·연산 비용은 미측정이다.',
             '', '**행동 이름을 예측하지 않으므로 행동 분류 F1은 측정하지 않았다.** 무라벨 구간 IoU·segment F1은 `unlabelled_segment_summary.csv`에 기하학적 진단으로 보관했으며, 의미를 포함한 action segmentation의 segmental F1과 구분한다. 희소 문구의 별칭/행동군 병합은 새 사람 검수 없이 수행하지 않았다. 원래 라벨을 등분한 민감도 행은 합성 정답이며 실제 라벨·검수 결과가 아니다.',
             '', '## 원자료와 재현', '',
             '- [고정 입력·코드 해시·설정](protocol.json) · [기본 검사](validation.json) · [독립 검사](independent_validation.json)',
             '- [전체 합산 지표](aggregate_scores.csv) · [영상별 지표](per_video_scores.csv) · [동일 개수 기준선](same_count_controls.csv)',
             '- [종류별 경계 recall](per_label_boundary_recall.csv) · [빈도·길이·밀도별 결과](stratified_recall.csv) · [라벨 분포](label_distribution.csv)',
             '- [빈도·구간 길이별 허용 오차 민감도](stratified_tolerance_sensitivity.csv)',
             '- [모든 예측 시각](predictions.json) · [기본 조건의 경계별 포착·오차](boundary_events_primary.csv)',
             '- [예측/정답 밀도 민감도](dense_prediction_stress.csv) · [무라벨 구간 지표](unlabelled_segment_summary.csv) · [paired 차이 구간](paired_cluster_differences_vs_uniform.csv)',
             '- [프로토콜·한계·재실행 안내](../../README.md)',
             '', '지표 참고: [scikit-learn macro/micro와 F-beta](https://scikit-learn.org/stable/modules/model_evaluation.html), [Saito·Rehmsmeier의 불균형 평가 연구](https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0118432), [Lea et al.의 segmental F1·edit와 과분할 설명 §4.1](https://arxiv.org/html/1611.05267#S4.SS1). 이 자료는 지표 선택의 근거이며 위 수치는 저장소의 이번 실제 실행 결과다.',
             '']
    (out/'report.md').write_text('\n'.join(text),encoding='utf-8')
    dump(out/'processing_provenance.json',{p.name:sha(p) for p in [HERE/'analyze.py',HERE/'validate.py',HERE/'make_report.py',HERE/'test_metrics.py',HERE/'README.md']})
    artifacts=[p for p in out.rglob('*') if p.is_file() and p.suffix not in ('.npz','.log','.png') and p.name!='artifact_hashes.json']
    dump(out/'artifact_hashes.json',{p.relative_to(out).as_posix():sha(p) for p in artifacts})
    print(json.dumps(dict(report=str(out/'report.md'),best=primary,precision=best['precision'],recall=best['recall'],f1=best['f1'],artifacts=len(artifacts))))


if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('run_path',type=Path);build(ap.parse_args().run_path)
