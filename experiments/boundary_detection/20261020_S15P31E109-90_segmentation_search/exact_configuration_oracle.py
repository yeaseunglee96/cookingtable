"""Exact integer fractional optimization and independent count-state DP."""
from fractions import Fraction


def validate(choices):
    assert choices and all(choices)
    references = []
    for rows in choices:
        assert len({r['n_ref'] for r in rows}) == 1
        for row in rows:
            assert all(isinstance(row[k], int) and row[k] >= 0 for k in ['tp', 'n_pred', 'n_ref'])
            assert row['tp'] <= min(row['n_pred'], row['n_ref'])
        references.append(rows[0]['n_ref'])
    assert sum(references) > 0
    return sum(references)


def exact_oracle(choices):
    """Dinkelbach with integer residuals;no floating stopping threshold."""
    validate(choices)
    ratio = Fraction(0)
    trace = []
    for iteration in range(1000):
        def objective(row):
            return (2*row['tp']*ratio.denominator-ratio.numerator*(row['n_pred']+row['n_ref']),
                    -row['n_pred'], row.get('source_run', ''), row.get('config_id', ''))
        selected = [max(rows, key=objective) for rows in choices]
        numerator = 2*sum(row['tp'] for row in selected)
        denominator = sum(row['n_pred']+row['n_ref'] for row in selected)
        updated = Fraction(numerator, denominator)
        residual = numerator*ratio.denominator-ratio.numerator*denominator
        trace.append(dict(iteration=iteration, ratio_before=[ratio.numerator, ratio.denominator],
                          ratio_after=[updated.numerator, updated.denominator], integer_residual=residual))
        if residual == 0:
            assert updated == ratio
            return updated, selected, trace
        assert updated >= ratio and residual > 0
        ratio = updated
    raise RuntimeError('Exact finite oracle did not converge')


def count_dynamic_oracle(choices):
    """For every attainable total prediction count,retain greatest total TP."""
    references = validate(choices)
    states = {0: 0}
    sizes = []
    for rows in choices:
        following = {}
        for count, tp in states.items():
            for row in rows:
                n = count+row['n_pred']
                value = tp+row['tp']
                if n not in following or value > following[n]:
                    following[n] = value
        states = following
        sizes.append(len(states))
    score = max(Fraction(2*tp, count+references) for count, tp in states.items())
    return score, dict(attainable_count_states_by_video=sizes, final_count_states=len(states))


def integer_certificate(choices, score):
    validate(choices)
    residuals = [max(2*r['tp']*score.denominator-score.numerator*(r['n_pred']+r['n_ref'])
                     for r in rows) for rows in choices]
    return sum(residuals), residuals
