"""Bind the completed finite-table oracle,exact certificate and32 witnesses."""
import csv
from datetime import datetime, timezone
from fractions import Fraction
import json
from pathlib import Path
from search import HERE, ROOT, sha, dump
from selected_tolerance_diagnostic import greedy_count, graph_count


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def main():
    folder = HERE/'diagnostics/20261020_whole_configuration_oracle_v3'
    target = folder/'publication_validation.json'
    assert not target.exists()
    result = read(folder/'receipt.json')
    protocol = read(folder/'protocol.json')
    exact = read(folder/'exact_optimization_validation.json')
    pipeline_path = HERE/'pipeline_receipts/20261020_configuration_oracle_v3_pipeline.json'
    pipeline = read(pipeline_path)
    assert result['status'] == exact['status'] == pipeline['status'] == 'passed'
    assert pipeline['exit_code'] == 0 and result['max_wave'] == protocol['max_wave'] == 50
    assert sha(HERE/'configuration_oracle_v3.py') == result['code_sha256'] == protocol['code_sha256']
    assert result['code_commit'] == protocol['code_commit']
    assert all(sha(HERE/n) == h for n, h in protocol['dependencies'].items())
    assert all(sha(HERE/n) == h for n, h in pipeline['source_hashes'].items())
    assert sha(folder/'protocol.json') == result['protocol_sha256']
    assert sha(folder/'exact_optimization_validation.json') == result['exact_optimization_sha256']
    score = Fraction(*exact['oracle_fraction'])
    assert score == Fraction(*result['oracle_fraction'])
    assert exact['integer_residual'] == sum(exact['residuals_by_video'].values()) == 0
    assert exact['float_solver_agrees'] is True
    states = exact['dynamic_count_validation']
    assert len(states['attainable_count_states_by_video']) == 32
    assert states['final_count_states'] == states['attainable_count_states_by_video'][-1] > 0
    baseline_path = HERE/'runs/20261020_wave29_context_neighbors32/protocol.json'
    assert sha(baseline_path) == protocol['baseline_protocol_sha256']
    items = {r['id']: r for r in read(baseline_path)['inputs']}
    assert len(items) == 32 and sum(len(r['boundaries']) for r in items.values()) == result['n_ref'] == 419
    assert sum(len(r['segments']) for r in items.values()) == 451
    assert all(sha(ROOT/r['label']) == r['label_sha256'] for r in items.values())
    witness = read(folder/'selected_oracle_witness.json')
    assert len(witness) == 32 and {r['video_id'] for r in witness} == set(items)
    assert sum(r['tp'] for r in witness) == result['oracle_tp']
    assert sum(r['n_pred'] for r in witness) == result['oracle_n_pred']
    assert score == Fraction(2*result['oracle_tp'], result['oracle_n_pred']+419)
    assert abs(float(score)-result['oracle_f1']) <= 1e-15
    for row in witness:
        item = items[row['video_id']]
        truth = [b['time_s'] for b in item['boundaries']]
        times = row['times_s']
        assert len(times) == row['n_pred'] and times == sorted(set(times))
        assert all(0 < t < item['duration_s'] for t in times)
        assert greedy_count(times, truth, 1) == graph_count(times, truth, 1) == row['tp']
    with (folder/'per_run_oracles.csv').open(encoding='utf-8-sig', newline='') as stream:
        per_run = list(csv.DictReader(stream))
    assert len(per_run) == result['included_runs'] == len(result['source_hashes'])
    assert sum(int(r['saved_rows']) for r in per_run) == result['saved_score_rows']
    for run, source in result['source_hashes'].items():
        base = HERE/'runs'/run
        for key, name in [('protocol_sha256', 'protocol.json'), ('validation_sha256', 'validation.json'),
                          ('score_sha256', source['score_path'])]:
            assert sha(base/name) == source[key]
        if 'publication_sha256' in source:
            assert sha(base/'publication_validation.json') == source['publication_sha256']
            assert read(base/'publication_validation.json')['status'] == 'passed'
    assert all(sha(HERE/'runs'/run/'predictions.jsonl.gz') == h for run, h in result['witness_prediction_hashes'].items())
    prior_path = HERE/'diagnostics/20261020_whole_configuration_oracle_v2/receipt.json'
    prior = read(prior_path)
    assert sha(prior_path) == protocol['prior_receipt_sha256']
    assert Fraction(*exact['prior_v2_fraction_reproduced']) == Fraction(2*prior['oracle_tp'], prior['oracle_n_pred']+prior['n_ref'])
    assert exact['prior_v2_rows_reproduced'] == prior['saved_score_rows']
    paths = ['protocol.json', 'receipt.json', 'exact_optimization_validation.json',
             'selected_oracle_witness.json', 'optimization_trace.json', 'per_run_oracles.csv',
             'report.md', 'interpretation.md']
    proof = dict(status='passed', created_utc=datetime.now(timezone.utc).isoformat(),
        verifier_sha256=sha(Path(__file__)), oracle_fraction=[score.numerator, score.denominator],
        oracle_f1=float(score), actual_detector_f1_claimed=False,
        compatible_completed_runs=result['included_runs'], score_rows=result['saved_score_rows'],
        witness_rows_rechecked=32, integer_residual=0, dynamic_count_states=states['final_count_states'],
        source_and_label_hashes_unchanged=True, output_hashes={n: sha(folder/n) for n in paths},
        pipeline_sha256=sha(pipeline_path), paid_calls=0, new_model_forwards=0,
        scope='Bind completed analysis inputs/source/outputs,exact certificate and rechecked32 witness counts. Other raw arrays retain their original evaluator provenance;not a deployable score or bound on new algorithms.')
    dump(target, proof)
    print(json.dumps({k: v for k, v in proof.items() if k != 'output_hashes'}))


if __name__ == '__main__':
    main()
