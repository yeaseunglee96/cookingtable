# Reverse-supported profile pilot passed;no detector metrics

Execution source commit:d255e32e3619b772b0afd95bb4725f51ccdb5900. Four fixed first-lexicographic
heldout queries,one per fold. This is a numerical pilot,not evidence of better F1.
The completed detector count remains52;best boundary F1 remains52.37%,85% unmet.

- All32historical feature caches loaded under original provenance guards.
-16original native curves checked;max difference5.2458e-15.
- All pilot reverse-template eligibility counts independently checked with direct
  squared subtraction and complete sorting rather than SciPy/partial partition.
-144reverse-score samples checked;max difference2.2204e-16.
- Actual wrapper time18.6432s;body17.0253s.
- No new video decode,encoder inference,trainable head or paid API call.

Across16780pilot query-frame/window/negative combinations,one-way supports16780,
reverse1supports446,reverse3supports1764,andreverse7supports4198. These are
unlabeled support counts,not action recall or ground-truth coverage. Tight reverse
support can suppress legitimate repetitions;do not assume higher precision/F1.

[Receipt](receipt.json),[support summary](support_summary.csv),
[kernel protocol](../../RECIPROCAL_PROFILE_PROTOCOL.md),
[frozen W53 grid](../../RECIPROCAL_SEARCH_PROTOCOL.md).

The separate candidate-location oracle supports404/419boundaries with6807existing
candidates,relaxed F1 ceiling98.18%;14references have no candidate within1s.
That oracle uses GT and ignores score/spacing/caps. It is not detector performance.
At least310TP are needed for85% even with0FP;current210TP/173FP remains far below
that requirement. No oracle positions/counts enter prospective scoring.
