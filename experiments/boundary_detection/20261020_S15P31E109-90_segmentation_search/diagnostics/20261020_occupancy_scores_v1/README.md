# Occupancy motif score preflight passed

This is score construction/checking, not a detector performance result. Best
observed +/-1 second F1 remains 52.37%; the 85% target remains unmet.

[Receipt](receipt.json), [per-curve checks](checks.json),
[protocol](../../OCCUPANCY_SCORE_PREFLIGHT_PROTOCOL.md),
[frozen W52 benchmark protocol](../../OCCUPANCY_MOTIF_SEARCH_PROTOCOL.md).

Actual wrapper time: 262.9312 seconds; probe body: 261.8642 seconds. Two numerical
threads; no new video decode, encoder inference, head training or paid API call.

- Generated 1,536 fold/query/view/order/window curves with 1,705,152 native values.
- Rebuilt all 384 descriptor tables with direct slice means, maximum error 0.0.
- Independently checked 4,608 complete-context native score samples (first,
  middle and last per curve), using direct squared vector subtraction/full sorting.
  Maximum score difference: 1.1963e-13. Remaining native points were not independently
  distance-recomputed; do not describe this as complete native distance replay.
- Checked all 330,156 candidate interpolation values with explicit bracketing and
  linear weights: maximum error 5.5512e-17.
- Checked 3,301,560 mixtures across both frozen objectives and five weights,
  including unchanged baseline outside complete context: maximum error 1.1103e-16.
- All source/input/output hashes and unchanged human reference hashes passed.

Execution provenance: the actual run was launched at `83dc24e5`; the original probe
records HEAD at completion, `73a32800`, in its `execution_code_commit` field. The
intervening commit only froze the benchmark grid/protocol. Every one of the seven
recorded execution source files was independently verified by Git show/SHA256 to
be byte-identical at launch, completion and the working tree. Preserve the original
receipt and distinguish end-of-run HEAD from launch HEAD when citing provenance.

The new score retains temporal direction; its unordered control removes bin order.
Reference pools exclude the outer fold and query source group. Pooling does not
balance action/source frequencies. These are untrained scene occupancy proxies,
not verified hand/tool semantics. Generalization and semantic accuracy are unproven.

Next: run the already frozen 2,066-configuration W52 benchmark, validate selected
predictions/metrics, inspect original-video errors and compare density/frequency
strata. Passing this preflight does not show better boundary recall or F1.
