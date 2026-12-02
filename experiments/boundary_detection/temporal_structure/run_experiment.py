"""저장 특징의 시간 구조 비교. 정답 시각은 검출·선택 함수에 전달하지 않는다."""
import hashlib
import importlib.metadata
import inspect
import json
import math
import platform
import sys
import time
from pathlib import Path

import cv2
import numpy as np
import ruptures as rpt
from scipy.ndimage import uniform_filter1d
from scipy.spatial.distance import pdist, squareform
from scipy.stats import rankdata

OUT = Path(__file__).resolve().parent
ROOT = next(p for p in OUT.parents if (p / 'AGENTS.md').is_file())
sys.path.insert(0, str(ROOT / 'experiments/archive/legacy/scripts'))
import compare_hs_v as base
import compare_pan_full as pan

CONFIG = {
    'version': 1, 'date_kst': '2026-10-12',
    'scope': '알려진 개발 영상의 후보·선택 관측 기회. 독립 평가나 자동 라벨 정확도 아님.',
    'saved_features': '2fps, 320x180, HS24x16 및 V16 L1 히스토그램. 새 특징 추출 없음.',
    'views': ['full', 'full_fixed'],
    'pan_choice': '기존 수동 초기화 고정 팬. 추적 유효성 대체 규칙을 새 변화점 정책과 섞지 않기 위해 선택. 기존 전체+추적 평균은 맥락 비교만.',
    'inputs': ['state', 'score'],
    'state': '각 HS/V의 sqrt 히스토그램을 연결하고 채널 수의 제곱근으로 나눔. full=400차원, full_fixed=800차원. 전 영상별 표준화 없음.',
    'score': '기존 인접 Bhattacharyya 거리의 영상 내 평균 동순위 백분위 결합. full=HS/V 평균, full_fixed=전체/고정팬 평균. 1차원, 상태 입력과 별도 실험.',
    'kernel': 'RBF exp(-gamma*||x-y||²), gamma=1/전체 쌍 제곱거리 중앙값; 중앙값0이면1. C KernelCPD의 클리핑 없는 비용으로 후보 병합 이득도 계산.',
    'fixed_k': 'ceil(duration_s/60*3), 의미 사건 수 추정이 아닌 사전 후보 예산 규칙',
    'primary_min_size_samples': 1, 'primary_min_segment_s': .5,
    'effective_jump_samples': 1, 'effective_boundary_grid_s': .5,
    'primary_smoothing_samples': 1, 'primary_smoothing_support_s': .5,
    'primary_smoothing_first_to_last_s': 0,
    'sensitivity': {'min_size_samples': 2, 'min_segment_s': 1,
                    'smooth_samples': 3, 'smooth_support_s': 1.5, 'smooth_first_to_last_s': 1,
                    'smooth': '중심 이동평균, 양끝 nearest padding. sqrt 상태 벡터에 적용, 재정규화 없음. 미래 .5초 사용.'},
    'pelt_penalties': [1., 3., 10.], 'pelt_candidate_cap': None,
    'pelt': 'ruptures KernelCPD C PELT; 벌점은 비용 단위. 후보 수 상한 아님. 후보 수에 맞춘 벌점 탐색 없음.',
    's2_grid_s': .5, 'mandatory_guard_s': 10, 'window_radius_s': 2,
    'common_allocator': '10초 guard 후 후보 우선순위별 ±2초 전체 창. 추가 6초 간격 없음. 남은 예산보다 크면 창 탈락. 잔여 자리는 기존 인접 점수 순위의 양끝으로 보충.',
    'candidate_priority': 'global_K: 인접 점수 내림차순; kernel: 두 인접 구간을 합칠 때 RBF 비용 증가량 내림차순; 동점은 이른 시각.',
    'legacy': '모든 인접 점수를 기존 전역 순위·6초 후보 간격으로 배정. 과거 저장 계획과 완전 일치 검사.',
    'boundary_mapping': '상태 b는 times[b-1],times[b]의 중간. 점수 b는 score_times[b-1],score_times[b] 중간. clip 끝 n은 후보에서 제외.',
    'frame_budget': '영상별 과거 3pm 실제 프레임 계획 수 유지. FC06=114, fixed10=999, BG=491.',
    'tokens': None, 'new_vlm_calls': 0, 'semantic_labels_generated': False,
    'timing': '저장 파일 읽기·표현 구성 / RBF 거리·대역폭·행렬 / 라이브러리 탐색 / 후보 점수 / 배정·진단을 별도 기록. CPU 단일 실행, 반복 분포 아님. 디코딩·GPU·VLM 전체 시간 아님.',
    'reference_use': '검출과 선택 후 기존 초안 진단에만 사용. FC06 및 모든 기존 사례는 개발 관찰. blind 성공 주장 금지.',
}
POLICIES = ['legacy', 'global_K', 'kernel_K', 'pelt_1', 'pelt_3', 'pelt_10', 'kernel_K_min2', 'kernel_K_smooth3']
NAMES = {'legacy': '기존 전역·6초 간격', 'global_K': '전역 상위 K·공통 배정',
         'kernel_K': 'RBF 고정 K·공통 배정', 'pelt_1': 'PELT 벌점 1',
         'pelt_3': 'PELT 벌점 3', 'pelt_10': 'PELT 벌점 10',
         'kernel_K_min2': '고정 K·최소 1초', 'kernel_K_smooth3': '고정 K·평활 1.5초'}

def read(p):
    """UTF-8 측정 JSON을 읽는다."""
    return json.loads(Path(p).read_text(encoding='utf-8'))

def save(p, obj):
    """새 실험 폴더에만 유한 수치 JSON을 저장한다."""
    p = Path(p); p.parent.mkdir(parents=True, exist_ok=True)
    assert p.resolve().is_relative_to(OUT.resolve())
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False), encoding='utf-8')

def digest(p):
    """입력 파일 내용의 SHA-256을 계산한다."""
    h = hashlib.sha256()
    with Path(p).open('rb') as f:
        for chunk in iter(lambda: f.read(1024*1024), b''): h.update(chunk)
    return h.hexdigest()

def load_inputs(cid, view, kind):
    """같은 저장 특징에서 상태 또는 기존 인접 점수 입력을 구성한다."""
    old = read(base.OUT/cid/'scan.json')
    tracked = read(pan.OUT/cid/'scan.json')
    scores = pan.compose_scores(old['signals'], tracked['signals'])
    key = 'full_hsv' if view == 'full' else 'full_fixed_mean'
    score = scores[key]
    if kind == 'score':
        x = score[:, None].astype('float64')
        timestamps = np.array([r['time_s'] for r in old['signals']])
    else:
        with np.load(base.OUT/cid/'histograms.npz') as a, np.load(pan.OUT/cid/'histograms.npz') as b:
            blocks = [a['full_hs'], a['full_v']]
            if view == 'full_fixed': blocks += [b['fixed_hs'], b['fixed_v']]
            assert all(np.allclose(z.sum(axis=1), 1, atol=1e-5) for z in blocks)
            x = np.concatenate([np.sqrt(z.astype('float64')) for z in blocks], axis=1) / math.sqrt(len(blocks))
            timestamps = a['times'].copy()
    assert len(x) == len(timestamps) and np.isfinite(x).all()
    return x, timestamps, score, old, key

def kernel_matrix(x):
    """중앙값 규칙으로 대역폭을 정하고 클리핑 없는 RBF 행렬을 만든다."""
    distances = pdist(x, metric='sqeuclidean')
    median = float(np.median(distances))
    gamma = 1/median if median > 0 else 1.
    gram = np.exp(-gamma * squareform(distances))
    integral = np.pad(gram, ((1, 0), (1, 0))).cumsum(axis=0).cumsum(axis=1)
    return gamma, median, integral

def segment_cost(integral, left, right):
    """区間のRBF特徴の平均からの偏差を計算。長さ−区間Gram和/長さ。"""
    size = right-left
    total = integral[right, right]-integral[left, right]-integral[right, left]+integral[left, left]
    return float(size-total/size)

def detect(x, timestamps, k, policy):
    """라이브러리 고정 K 또는 PELT로 분할하고 경계 병합 비용을 점수화한다."""
    smooth = 3 if policy.endswith('smooth3') else 1
    minimum = 2 if policy.endswith('min2') else 1
    start = time.perf_counter()
    signal = uniform_filter1d(x, smooth, axis=0, mode='nearest') if smooth > 1 else x
    gamma, median, integral = kernel_matrix(signal)
    prep_s = time.perf_counter()-start
    algo = rpt.KernelCPD(kernel='rbf', min_size=minimum, jump=1, params={'gamma': gamma}).fit(signal)
    assert algo.jump == 1 and algo.min_size == minimum
    penalty = float(policy.split('_')[1]) if policy.startswith('pelt_') else None
    start = time.perf_counter()
    breaks = algo.predict(pen=penalty) if penalty is not None else algo.predict(n_bkps=k)
    search_s = time.perf_counter()-start
    start = time.perf_counter()
    candidates = []
    bounds = [0]+breaks
    for i, b in enumerate(breaks[:-1]):
        left, right = bounds[i], breaks[i+1]
        merit = segment_cost(integral, left, right)-segment_cost(integral, left, b)-segment_cost(integral, b, right)
        candidates.append({'break_index': int(b), 'time_s': float((timestamps[b-1]+timestamps[b])/2),
                           'score': merit, 'left_segment': [left, b], 'right_segment': [b, right]})
    merit_s = time.perf_counter()-start
    return candidates, dict(breaks_including_terminal=[int(b) for b in breaks], gamma=gamma,
        pairwise_squared_distance_median=median, penalty=penalty, requested_k=k if penalty is None else None,
        candidate_cap=k if penalty is None else None, effective_min_size_samples=minimum,
        min_segment_s=minimum*.5, effective_jump_samples=algo.jump, boundary_grid_s=.5,
        smoothing_samples=smooth, smoothing_support_s=smooth*.5, smoothing_first_to_last_s=(smooth-1)*.5,
        smoothing_lookahead_s=(smooth//2)*.5, input_samples=len(x), input_dimensions=x.shape[1],
        timing={'kernel_preparation_s': prep_s, 'library_search_s': search_s, 'candidate_merit_s': merit_s},
        objective_cost=sum(segment_cost(integral, a, b) for a, b in zip(bounds[:-1], breaks)))

def allocate(candidates, signals, scores, duration, budget, gap=0):
    """후보 수와 무관하게 실제 고유 프레임 수를 예산에 맞추고 모든 탈락 이유를 남긴다."""
    grid = np.arange(0, duration-1e-8, .5)
    selected = set(range(0, len(grid), 20)); guards = sorted(selected)
    assert len(selected) <= budget <= len(grid)
    accepted, traces = [], []
    for priority, c in enumerate(sorted(candidates, key=lambda c: (-c['score'], c['time_s'])), 1):
        t = c['time_s']; missing = set(np.flatnonzero(abs(grid-t) <= 2))-selected
        blockers = [a['time_s'] for a in accepted if abs(a['time_s']-t) < gap]
        reason = 'gap' if blockers else 'covered' if not missing else 'budget' if len(selected)+len(missing) > budget else 'accepted'
        traces.append(dict(priority=priority, time_s=t, score=c['score'], reason=reason,
                           used_before=len(selected), marginal_frames=len(missing), blocking_centers_s=blockers))
        if reason == 'accepted': selected.update(missing); accepted.append(c)
    after_windows = len(selected); filled = []
    for i in sorted(range(len(signals)), key=lambda i: (-scores[i], signals[i]['time_s'])):
        for t in [signals[i]['left_s'], signals[i]['right_s']]:
            j = min(len(grid)-1, int(round(t*2)))
            if len(selected) < budget and j not in selected: selected.add(j); filled.append(float(grid[j]))
    assert len(selected) == budget
    return dict(frame_plan_s=[float(grid[i]) for i in sorted(selected)],
                allocated_candidates=sorted(accepted, key=lambda c: c['time_s']), candidate_trace=traces,
                guard_frame_count=len(guards), window_added_frame_count=after_windows-len(guards),
                residual_frame_count=len(filled), residual_frame_times_s=filled,
                candidate_count=len(candidates), allocated_candidate_count=len(accepted),
                candidate_rejections={r: sum(t['reason']==r for t in traces) for r in ['gap','covered','budget']})

def diagnostics(times, candidates, refs):
    """초안 경계 전후 표본 폭·후보 거리·동작 구간 내 시간 표본 수. 모델 정확도 아님."""
    rows = []
    for r in refs:
        lo, hi = r['interval_s']; before = [t for t in times if t <= lo]; after = [t for t in times if t >= hi]
        bracket = [before[-1], after[0]] if before and after else None
        width = bracket[1]-bracket[0] if bracket else None
        row = dict(reference_id=r['id'], interval_s=r['interval_s'], observation_bracket_s=bracket,
                   observation_width_s=width, fine_observation=width is not None and width <= 1+1e-8,
                   within_3s=width is not None and width <= 3+1e-8,
                   nearest_raw_candidate_distance_s=min((max(lo-c['time_s'], c['time_s']-hi, 0) for c in candidates), default=None))
        if 'action_start_s' in r:
            a, b = r['action_start_s'], r['action_end_s']
            row.update(possible_action_frame_count=sum(a[0] <= t <= b[1] for t in times),
                       certain_action_interior_frame_count=sum(a[1] < t < b[0] for t in times))
        rows.append(row)
    return rows

def coverage(times, duration):
    """전체 시간축의 가장 긴 선택 간격 및 20초 창별 표본 수. 정답 없이 계산 가능."""
    gaps = np.diff(times)
    return dict(max_selected_gap_s=float(max(gaps, default=0)),
                p95_selected_gap_s=float(np.percentile(gaps, 95)) if len(gaps) else None,
                tail_without_selected_frame_s=duration-times[-1],
                per_20s_frame_counts=[sum(lo <= t < min(duration, lo+20) for t in times) for lo in np.arange(0, duration, 20)])

def aggregate(plans):
    """고정10·BG를 분리해 알려진 초안의 관측 기회만 집계한다."""
    result = []
    for cohort in ['fixed10', 'BG']:
        for view in CONFIG['views']:
            for kind in CONFIG['inputs']:
                for policy in POLICIES:
                    ps = [p for p in plans if (p['clip_id']=='BG') == (cohort=='BG') and p['view']==view and p['input']==kind and p['policy']==policy]
                    ds = [d for p in ps for d in p['diagnostics']]
                    es = [d for d in ds if d['reference_id'].endswith('_start')]
                    result.append(dict(cohort=cohort, view=view, input=kind, policy=policy,
                        frames=sum(p['frame_count'] for p in ps), candidates=sum(p['candidate_count'] for p in ps),
                        allocated_candidates=sum(p['allocated_candidate_count'] for p in ps),
                        residual_frames=sum(p['residual_frame_count'] for p in ps), reference_boundaries=len(ds),
                        fine_boundaries=sum(d['fine_observation'] for d in ds), within_3s_boundaries=sum(d['within_3s'] for d in ds),
                        no_action_sample_events=sum(d['possible_action_frame_count']==0 for d in es), events=len(es),
                        raw_candidates_within_1s=sum(d['nearest_raw_candidate_distance_s'] is not None and d['nearest_raw_candidate_distance_s'] <= 1 for d in ds),
                        algorithm_elapsed_s=sum(p['algorithm_elapsed_s'] for p in ps),
                        max_selected_gap_s=max(p['coverage']['max_selected_gap_s'] for p in ps)))
    return result

def freeze_inputs():
    """사용 입력 및 보호할 이전 실험·스키마의 내용 해시를 실행 전에 고정한다."""
    paths = [ROOT/'research/collections/fixed_camera_cooking/manifest.json', ROOT/'experiments/archive/legacy/scripts/compare_hs_v.py', ROOT/'experiments/archive/legacy/scripts/compare_pan_full.py',
             ROOT/'research/decisions/methodology_review/report.html', ROOT/'experiments/frame_sampling/fc06_budget_diagnosis/report.html',
             ROOT/'experiments/frame_sampling/fc06_budget_diagnosis/summary.json', ROOT/'experiments/frame_sampling/fixed_camera_pilot/visual_drafts.json',
             ROOT/'experiments/review_loop/bulgogi_tracked/reference.json']
    for v in base.videos():
        cid = v['clip_id']; paths.append(Path(v['path']))
        paths += [base.OUT/cid/'scan.json', base.OUT/cid/'histograms.npz', pan.OUT/cid/'scan.json', pan.OUT/cid/'histograms.npz']
        paths += [pan.OUT/'plans'/cid/f'{m}_3pm.json' for m in ['full_hsv','full_fixed_mean','full_tracked_mean']]
    hashes = {p.relative_to(ROOT).as_posix(): digest(p) for p in paths}
    protected = {}
    for folder in ['db/prototypes/recipe_schema_v1', 'experiments/frame_sampling/fc06_budget_diagnosis', 'experiments/frame_sampling/hs_v_ablation', 'experiments/frame_sampling/pan_full_hsv']:
        for p in (ROOT/folder).rglob('*'):
            if p.is_file() and p.suffix in ['.json','.html','.sql','.py'] and not {'node_modules','__pycache__'} & set(p.parts):
                protected[p.relative_to(ROOT).as_posix()] = digest(p)
    save(OUT/'input_hashes.json', dict(inputs=hashes, protected_previous_outputs=protected))
    return hashes

def run():
    """프로토콜을 결과보다 먼저 저장하고 모든 조건을 전 영상에 동일 적용한다."""
    if (OUT/'summary.json').exists(): raise RuntimeError('기존 실행을 덮어쓰지 않습니다. 새 버전 폴더를 사용하세요.')
    save(OUT/'protocol.json', CONFIG)
    input_hashes = freeze_inputs()
    versions = {m: importlib.metadata.version(m) for m in ['ruptures','numpy','scipy','opencv-python','matplotlib','playwright']}
    save(OUT/'environment.json', dict(python=sys.version, executable=sys.executable, platform=platform.platform(),
        packages=versions, isolation='ruptures는 .venv에만 설치; 기존 numpy/scipy 등은 --system-site-packages로 읽기 공유',
        implementation_source_hash=digest(inspect.getfile(rpt.KernelCPD)), effective_jump_note='KernelCPD 1.1.10은 jump 인자를 무시하고1로 고정. 이번 실행1을 검사.',
        command='.venv/Scripts/python.exe run_experiment.py', cpu=platform.processor()))
    refs = base.references(); plans = []; clips = []; start_run = time.perf_counter()
    for v in base.videos():
        cid = v['clip_id']; clip_refs = [r for r in refs if r['clip_id']==cid]
        old = read(base.OUT/cid/'scan.json'); duration = old['duration_s']
        baseline = read(pan.OUT/'plans'/cid/'full_hsv_3pm.json'); budget = baseline['frame_count']; k = math.ceil(duration/60*3)
        clips.append(dict(clip_id=cid, duration_s=duration, budget=budget, requested_k=k,
                          source_offset_s=v['source_offset_s'], source_sha256=old['source_sha256'], sampled_frames=old['sampled_frames']))
        for view in CONFIG['views']:
            for kind in CONFIG['inputs']:
                start = time.perf_counter(); x, stamps, scores, old, key = load_inputs(cid, view, kind); input_elapsed = time.perf_counter()-start
                input_meta = dict(input_array_sha256=hashlib.sha256(np.ascontiguousarray(x).tobytes()).hexdigest(),
                                  timestamp_array_sha256=hashlib.sha256(stamps.tobytes()).hexdigest(), shape=list(x.shape), load_and_representation_s=input_elapsed)
                for policy in POLICIES:
                    start = time.perf_counter()
                    if policy in ['legacy','global_K']:
                        indices = sorted(range(len(scores)), key=lambda i: (-scores[i], old['signals'][i]['time_s']))
                        if policy=='global_K': indices = indices[:k]
                        candidates = [dict(time_s=old['signals'][i]['time_s'], score=float(scores[i]), adjacent_pair_index=i) for i in indices]
                        detector = dict(requested_k=k if policy=='global_K' else None, candidate_cap=k if policy=='global_K' else None,
                                        penalty=None, input_samples=len(x), input_dimensions=x.shape[1],
                                        note='상태 조건의 전역 기준선은 같은 저장 히스토그램의 기존 인접 점수 사용. 점수 조건과 동일.')
                    else: candidates, detector = detect(x, stamps, k, policy)
                    detected_elapsed = time.perf_counter()-start
                    start = time.perf_counter()
                    allocation = allocate(candidates, old['signals'], scores, duration, budget, 6 if policy=='legacy' else 0)
                    allocated_elapsed = time.perf_counter()-start
                    ts = allocation['frame_plan_s']
                    ds = diagnostics(ts, candidates, clip_refs)
                    baseline_ts = read(pan.OUT/'plans'/cid/f'{key}_3pm.json')['frame_plan_s']
                    if policy=='legacy': assert ts==baseline_ts
                    row = dict(clip_id=cid, view=view, input=kind, policy=policy, common_budget=budget, frame_count=len(ts),
                        input_metadata=input_meta, raw_candidates=sorted(candidates, key=lambda c:c['time_s']), detector=detector,
                        candidate_generation_s=detected_elapsed, allocation_s=allocated_elapsed,
                        algorithm_elapsed_s=detected_elapsed+allocated_elapsed, diagnostics=ds, coverage=coverage(ts,duration),
                        gained_frame_times_s=sorted(set(ts)-set(baseline_ts)), lost_frame_times_s=sorted(set(baseline_ts)-set(ts)), **allocation)
                    plans.append(row); save(OUT/'plans'/cid/f'{view}_{kind}_{policy}.json', row)
                print(f'{cid} {view}/{kind}: 완료', flush=True)
    summary = dict(status='known_development_sampling_opportunity_not_label_accuracy', config=CONFIG, clips=clips,
        input_hashes=input_hashes, frozen_references=refs, aggregate=aggregate(plans), policies=NAMES,
        plan_count=len(plans), run_wall_s=time.perf_counter()-start_run, new_vlm_calls=0, actual_vlm_input_frames=0,
        planned_unique_frames_per_complete_condition=1490, actual_input_tokens=None, actual_output_tokens=None,
        actual_api_spend=None, complete_event_miss_rate=None, safe_skip_probability=None, autolabel_f1=None,
        independent_human_ground_truth=False, company_input_and_training_target='미확인',
        fixed_camera='개발 실험 조건. 회사 필수 요구가 아님.',
        limitations=['고정10개32.25분 중8개 동일 제작자. BG986초는 별도 영상·큰 단계 초안.',
            '3개 투입의6개 경계는 선택된 Codex 초안이며6개 독립 사건이 아님. BG7개도 전체 정답 아님.',
            '관측 폭은 정답 구간 바깥의 선택 표본 사이 간격. 모델 경계 오차가 아님.',
            '상태와 차분 입력 비교는 입력 표현과 검출 대상도 바뀜. 순수 선택 정책 효과라고 부르지 않음.',
            'RBF 상태의 sqrt·동일 채널 가중 기하와 기존 인접 백분위 순위는 다른 점수 규칙. 특징 추출 교체 없음; 방법 패키지 비교.',
            '공통 배정 잔여 표본은 전역 점수로 채움. 결과를 순수 변화점 표본만의 효과라고 부를 수 없음.',
            '최소 .5초 구간·평활 없음도 .5초 미만 사건과 약한 색 변화 검출을 보장하지 않음.',
            '반복 타이밍·전체 디코딩·GPU 처리·모델 판독·회사 학습 결과 미측정.',
            '기존 Luna 결과를 새 프레임 조건의 모델 응답으로 재사용하지 않음.'])
    save(OUT/'summary.json', summary)
    print(f'{len(plans)} 계획 저장; 알고리즘 실행 {summary["run_wall_s"]:.2f}초', flush=True)

if __name__ == '__main__': run()
