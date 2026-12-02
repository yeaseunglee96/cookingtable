# W52 planned benchmark: signed versus unordered occupancy motifs

Freeze the accompanying config before any detector metric evaluation. The score
preflight may still fail; preserve that failure and repair the calculation without
choosing a grid from metric results. Only a passed, source-matching, input-matching
score preflight permits this benchmark. No W52 performance is claimed yet.

Same 32 development-exposed videos, 22 source groups, 451 unchanged human intervals,
419 boundaries and original four group folds. Primary target is +/-1 second
one-to-one boundary micro F1 85%; retain the original human segmentation density.
Also report P/R, FP/minute, per-video macro F1, same-policy interval IoU, density
strata and action-frequency strata. Use the existing density/frequency definitions.
The same selected predictions may be evaluated at +/-3 seconds as a diagnostic;
do not count this as primary-target achievement or retune for that tolerance.

## Fixed comparison and selection

- Two frozen W42 joint75 controls (old F1-selected and old IoU-selected), retaining
  their actual outer-training fold configurations.
- 48 old-score regrid controls: 2 frozen objectives times 4 floors times 3 spacing
  values times 2 caps. These isolate changes to the selection operating point.
- Six motif conditions: 3 views times signed/unordered time order. Each includes
  2 windows times 7 score mixtures times 24 operating points = 336 configurations.
  The seven mixtures are .25/.5/.75 motif weight for each of the two frozen
  objectives, plus one pure motif cue. Do not duplicate the pure cue per baseline.
- Total 2,066 configurations, 66,112 held-out configuration/video prediction rows,
  and 264,448 outer-fold/query/configuration evaluations. Settings are not distinct
  model counts. Equivalent predictions remain recorded.

Use the existing exact positive-utility selector with floor, spacing and optional
ceil(duration/60*6) cap. Floors [.35,.45,.5,.55], spacing [.5,1,2] seconds, cap none
or 6/minute. Pure cue has zero outside full native context; mixtures keep the old
baseline there, as predeclared in the score preflight.

For each outer fold choose configurations from the other three folds only. The
reference pool for every query also excludes that outer fold and all videos in
the query source group. Select both F1 and interval-IoU objectives, independently,
with stable config-ID tie breaking. Report unrestricted choice and each of the
seven restrictions (six motif conditions and regrid). Different objective policies
must not be merged into one claimed F1/IoU pair.

The descriptor/exemplar generation remains fixed by OCCUPANCY_MOTIF_PROTOCOL.md.
No head training, encoder inference, query label/count input to score derivation,
paid API call, or human label edits. Pooled template counts are not balanced by
action/source frequency; report the corresponding limitation and frequency strata.

## Required evidence

Preserve execution/evaluation source commits and hashes, original/label/cache
hashes, every configuration and held-out prediction, fold training ranking tables,
selected predictions, failures and logs. Independently check all prediction
constraints and inherited arrays, selected utility optima, matching counts,
precision/recall/F1 and interval overlap. Reconcile stored training selections and
fixed-tolerance summaries. Inspect actual original-video boundary misses and false
positives for the main policy and predeclared color/signed and background/signed
restrictions, with exact reuse allowed only for already reviewed identical sheets.
Explain density/frequency tradeoffs and failure mechanisms; retain unsuccessful
conditions. No model-semantic accuracy or independent-final-evaluation claim.

Publish checked source before execution and checked results/review artifacts after
execution. Keep the 85% goal active unless the full original objective is verified.
