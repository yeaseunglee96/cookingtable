"""Whole-cache input equivalence and four fixed, previously inspected scene traces."""
import json
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
from search import HERE, ROOT, sha, dump, table


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def main():
    crop = HERE / 'feature_sets/20261020_tile_content_profiles_v1'
    full = HERE / 'feature_sets/20261020_letterbox_content_profiles_v1'
    for folder in [crop, full]:
        assert read(folder / 'independent_cache_validation.json')['status'] == 'passed'
    records = {name: read(folder / 'receipts.json') for name, folder in [('crop', crop), ('full', full)]}
    assert set(records['crop']) == set(records['full']) and len(records['crop']) == 32
    out = HERE / 'diagnostics/20261020_view_content_fixed_cases_v1'
    out.mkdir(exist_ok=False)
    loaded = {}; comparisons = []
    for vid in sorted(records['full']):
        values = {}
        for name in ['crop', 'full']:
            record = records[name][vid]
            assert sha(ROOT / record['source']) == record['sha256']
            with np.load(ROOT / record['source']) as arrays:
                values[name] = {k: arrays[k].copy() for k in arrays.files if k != 'assignments'}
        a, b = values['crop'], values['full']
        for key in ['times', 'source_times', 'valid_comparisons']:
            np.testing.assert_array_equal(a[key], b[key])
        valid = a['valid_comparisons']
        row = dict(video_id=vid, valid_comparisons=int(valid.sum()), methods={})
        for index, name in enumerate(['fixed4', 'assignment4', 'nearest4']):
            x, y = a['scores_2fps'][:, :, index][valid], b['scores_2fps'][:, :, index][valid]
            row['methods'][name] = dict(raw_positions=len(x), raw_positions_exact=int(np.count_nonzero(x == y)),
                maximum_raw_difference=float(np.max(abs(x-y))),
                channel_array_exact=bool(np.array_equal(a[name], b[name])),
                profile_arrays_exact=sum(int(np.array_equal(a[f'{name}_w{w}'], b[f'{name}_w{w}'])) for w in [2, 4]),
                maximum_profile_difference=max(float(np.max(abs(a[f'{name}_w{w}']-b[f'{name}_w{w}']))) for w in [2, 4]))
        comparisons.append(row)
        if vid in ['237df28acd31', 'dccab305e722', '1664b84896bf', '42eb79bb7b8d']:
            loaded[vid] = values
    assert sum(r['valid_comparisons'] for r in comparisons) == 70280
    equivalence = dict(status='whole_cache_view_comparison_complete', videos=32,
        valid_comparisons=70280, methods=3, compared_channel_arrays=96, compared_profile_arrays=192,
        per_video=comparisons, source_hashes={name: {n: sha(folder/n) for n in ['protocol.json', 'receipts.json', 'independent_cache_validation.json']} for name, folder in [('crop', crop), ('full', full)]},
        generator_sha256=sha(Path(__file__)),
        scope='All same-method crop/full arrays compared at identical time grids. Differences do not establish detection improvement or isolated coverage effects.',
        new_model_forwards=0, new_decoded_frames=0, paid_calls=0)
    dump(out / 'view_equivalence.json', equivalence)
    run = HERE / 'runs/20261020_wave43_late_profiles32'
    cases = [('237df28acd31', 233., 'counter wiping', 'e/false_positive_review/cases.json', 'prediction_time_s'),
             ('dccab305e722', 65., 'vegetable addition', 'e/visual_cases.json', 'reference_time_s'),
             ('1664b84896bf', 61.5, 'rare-label missed action', 'recall_tradeoff_cases/cases.json', 'reference_time_s'),
             ('42eb79bb7b8d', 9., 'oil addition to waiting', 'recall_tradeoff_cases/cases.json', 'reference_time_s')]
    plt.rcParams.update({'svg.fonttype': 'none', 'svg.hashsalt': 'S15P31E109-90-view-content-v1', 'axes.spines.top': False, 'axes.spines.right': False})
    fig, axes = plt.subplots(4, 1, figsize=(10, 11), sharex=True)
    rows = []; evidence = []
    for ax, (vid, event, title, relative, key) in zip(axes, cases):
        path = run / relative
        matches = [r for r in read(path) if r['video_id'] == vid and abs(r[key]-event) < 1e-9]
        assert len(matches) == 1
        case = matches[0]; image = path.parent / case['image']
        review_path = path.parent / 'agent_review_complete.json'; review = read(review_path)
        assert review['status'] == 'agent_sampled_frame_review_complete'
        assert sha(image) == case['image_sha256'] == review['image_hashes'][case['image']]
        values = loaded[vid]; times = values['crop']['source_times']
        index = int(np.argmin(abs(times-event))); keep = (times >= event-5) & (times <= event+5)
        row = dict(video_id=vid, event_s=event, native_sample_s=float(times[index]))
        for view, style in [('crop', '--'), ('full', '-')]:
            assert values[view]['valid_comparisons'][index, 1]
            for method, color, j in [('fixed', '#0072b2', 0), ('assignment', '#d55e00', 1)]:
                scores = values[view]['scores_2fps'][:, 1, j]
                ax.plot(times[keep]-event, scores[keep], color=color, linestyle=style, label=f'{view} {method}')
                row[f'{view}_{method}'] = float(scores[index])
        ax.axvline(0, color='black', linestyle=':', linewidth=.8)
        ax.set_title(f'{vid}: {title}, {event:g}s', loc='left'); ax.set_ylabel('mean cosine cost')
        rows.append(row)
        evidence.append(dict(video_id=vid, event_s=event, case_path=path.relative_to(HERE).as_posix(), case_sha256=sha(path),
            source_image=image.relative_to(HERE).as_posix(), image_sha256=sha(image),
            prior_agent_review=review_path.relative_to(HERE).as_posix(), prior_agent_review_sha256=sha(review_path),
            crop_feature_sha256=records['crop'][vid]['sha256'], full_feature_sha256=records['full'][vid]['sha256']))
    axes[0].legend(loc='upper right', ncol=2)
    axes[-1].set_xlabel('Seconds relative to previously inspected event')
    fig.tight_layout(); fig.savefig(out / 'traces.svg'); fig.savefig(out / 'traces.png', dpi=140); plt.close(fig)
    table(out / 'values.csv', rows)
    report = '''# 같은 네 장면의 크롭·전체 화면 내용 변화

기존 W43에서 확인한 조리대 닦기·채소 추가·희귀 라벨 행동·기름 추가 뒤 대기 네 장면을 그대로 비교한다. 새 특징이나 점수를 보고 사례를 바꾸지 않았다. 기존 원본 시트·검토 영수증의 해시를 재확인해 재사용하며 새 디코딩·인코더·사람 검수는 없다.

그래프는 같은1초 전후 창·1초 중심 간격의 원래2fps 비용이다. 파랑은 같은 위치,주황은 최소 비용 일대일 대응이며 점선은 기존 중심 크롭,실선은 전체 화면 letterbox다. 세로선은 이전에 확인한 정답/예측 시점이고 새 검출기의 경계가 아니다. 별도 정규화·68차원 프로파일·최근접 사례 점수도 이 그래프에 표시하지 않는다.

![고정 장면의 원시 비용](traces.svg)

전체32편의 같은 시각·같은 방법 배열을 view_equivalence.json에서 비교했다. 값이 달라지거나 비용이 낮아지는 것만으로 올바른 경계가 더 잘 검출됐다는 결론을 낼 수 없다. 전체 화면의 관측 범위·대상 크기·패딩이 함께 바뀐다. 네 개발 사례는 일반화 성능이나85% 달성의 근거가 아니며 후속 W44의 저장 예측·독립 검증·원본 표본 확인이 필요하다.
'''
    (out / 'report.md').write_text(report, encoding='utf-8')
    dump(out / 'receipt.json', dict(status='fixed_scene_view_trace_complete_agent_plot_review_pending', cases=4,
        source_hashes=equivalence['source_hashes'], evidence=evidence,
        figure_sha256=sha(out / 'traces.svg'), values_sha256=sha(out / 'values.csv'),
        report_sha256=sha(out / 'report.md'), equivalence_sha256=sha(out / 'view_equivalence.json'),
        generator_sha256=sha(Path(__file__)), scope='Four previously inspected scenes, raw feature comparison only; no new detector or human review.',
        new_model_forwards=0, new_decoded_frames=0, paid_calls=0))
    print(json.dumps(rows), flush=True)


if __name__ == '__main__':
    main()
