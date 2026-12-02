"""Render saved conditions only after prediction/selection/interval verification."""
import argparse
import json
from pathlib import Path
import math
from search import HERE, sha, dump, aggregate
from compare_runs import read_run


def main(run):
    source = HERE/'runs'/run;out = source/'family_conditions'
    assert not (out/'report.md').exists() and not (out/'report_consistency_validation.json').exists()
    for name in ['border_change_prediction_validation.json', 'selection_consistency_validation.json', 'inherited_control_validation.json']:
        assert json.loads((source/name).read_text(encoding='utf-8'))['status'] == 'passed'
    verification = json.loads((out/'independent_interval_validation.json').read_text(encoding='utf-8'))
    assert verification['status'] == 'passed' and verification['rows_checked'] == 448
    receipt = json.loads((out/'receipt.json').read_text(encoding='utf-8'))
    assert receipt['status'] == 'passed' and receipt['source_prediction_sha256'] == sha(source/'predictions.jsonl.gz')
    summary = json.loads((out/'summary.json').read_text(encoding='utf-8'))
    assert len(summary) == 14
    lines = ['# 같은 격자의 외곽 변화 조건', '',
        '같은 개발 노출32편의 학습 선택 결과다. 새 여섯 조건은 각336설정,기존 점수 재탐색은48설정이다. 원래 두정책 대조는 주폴더에 별도 보존한다. 전체 탐색 수 차이와 반복 개발 노출 때문에 독립 일반화/인과 효과로 해석하지 않는다.', '',
        '| 조건 / 선택 목표 | P | R | F1 ±1초 | 별도 일대일 IoU | FP/분 | 예측/정답 |',
        '|---|---:|---:|---:|---:|---:|---:|']
    for variant in sorted(receipt['family_configurations']):
        protocol, items, rows, _ = read_run(out, variant)
        minutes = sum(r['duration_s'] for r in items.values())/60
        for objective in ['boundary_f1', 'interval_iou']:
            chosen = [r for r in rows if r['objective'] == objective];assert len(chosen) == 32
            computed = aggregate(chosen)
            saved = next(r for r in summary if r['policy'] == variant+'/'+objective)
            for key, value in computed.items():
                assert math.isclose(value, saved[key], rel_tol=1e-10, abs_tol=1e-10)
            lines.append(f"| {variant}/{objective} | {100*computed['precision']:.2f}% | {100*computed['recall']:.2f}% | {100*computed['f1']:.2f}% | {100*computed['gt_matched_miou_macro_video']:.2f}% | {computed['fp']/minutes:.3f} | {computed['n_pred']}/{computed['n_ref']} |")
    lines += ['', '같은 행의F1/IoU를 함께 읽는다. F1목표와 IoU목표에서 좋은 숫자만 합쳐 한 정책의 결과로 보고하지 않는다. 색/배경 마스크는 사람·도구 인식 확률이 아니다. 고정정책±3초·밀도/라벨빈도층·원본 FP/FN 검토는 별도로 필요하며,추가 경계 수만으로 개선이라고 하지 않는다.', '']
    (out/'report.md').write_text('\n'.join(lines), encoding='utf-8')
    dump(out/'report_consistency_validation.json', dict(status='passed', variants=7, summary_rows=14,
        report_sha256=sha(out/'report.md'), summary_sha256=sha(out/'summary.json'),
        generator_sha256=sha(Path(__file__)), reader_sha256=sha(HERE/'compare_runs.py'),
        scope='Saved condition tables/metrics consistent;not new inference or original-frame review.', model_calls=0, paid_calls=0))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__);parser.add_argument('run')
    main(parser.parse_args().run)
