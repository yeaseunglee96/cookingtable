# W55 fixed whole-video interval path experiment

Freeze before detector metrics;preparation is not a detector result. Use original
32videos/22groups,451human segments/419boundaries,original4outer folds and all
genuine W36candidate anchors. Primary target remains +/-1s one-to-one micro F185%.
Fixed3second diagnostics do not replace or retune that target. The cohort has
repeated development exposure;this is not independent final confirmation.

Eight energies:query-only whole-span SSE and two-half SSE;reference whole/ordered
halves each with duration weight0/.25/1. Use the exact published numerical
preparations and original approved letterbox DINO features. Query centering/RMS
uses unlabeled full-video features. Reference templates exclude the query outer
fold and source group. Training selection reuses training labels/features and may
be optimistic;retain that limitation rather than claim nested training validation.

Each energy combines either frozen F1 or IoU boundary score with interval weights
.1/.3/1/3,floors.35/.50/.65 and spacings.5/1/2seconds:8x2x4x3x3=576configs. Add18
matched score-only regrids and2exact original controls:596total,76288outer-query
evaluations and19072held-out rows. New path/regrid policies have no cut-count cap.
The original controls retain their original cap and tie implementation. Thus new
policies infer granularity through boundary utility and whole-interval cost,never
through a query GT count or a forced equally spaced schedule.

Maximize sum of score-floor over cuts minus energy weight times the full partition
cost. Individual cut utility can be negative;the global path must justify it.
Apply spacing only between interior cuts. Empty predictions remain allowed.
The vectorized uncapped decoder must reproduce the scalar oracle,including ties;
keep the capped scalar implementation for numerical controls only. Lexicographic
ties prefer fewer cuts,then earlier edge indices. All output cuts remain genuine
anchors,with no GT-assisted relocation or hidden candidate filtering.

Choose maximum outer-training micro F1 and separately macro-video GT-matched IoU;
tie by config ID. Preserve both main policies and the8energy plus1regrid condition
restrictions under both objectives:64main and576conditional rows. These are
correlated selections within one search,not independent experiments. Report
same-policy P/R/F1,interval and symmetric IoU,FP/min,macro-video F1 and both human
density/exact-label-frequency strata. No class precision for unclassified extra
boundaries. The label-free whole/half controls are necessary:phase sensitivity and
more flexible residuals alone do not establish semantic action recognition.

Required numeric evidence includes source/label/original/cache hashes,all96bank
exclusions,all prediction constraints,64exact old controls,selected independent
boundary and interval matchings,training rankings/ties and selected global path
optimum checks using a separate DAG solver. Record interval-cost table hashes and
chosen-path energy witnesses. Production energy caches can remain local,provided
reconstruction source/inputs and actual numeric verification are preserved. Do not
call a sampled cost audit a full independent recomputation of every table.

Predeclare sampled original-frame reviews for main policy,reference_halves_a025
and query_halves using the existing8case protocol. Any extra condition inspection
chosen after metrics is posthoc and must be identified. Keep meaningful internal
actions,incidental motion,quiet transitions,early/late cuts and one-to-one
competition distinct,without rewriting human density. Publish only after checks
and actual sampled review pass. Paid API/new encoder/head counts stay0;upstream
feature extraction retains its own historical usage. CPU2threads,no sharedGPU.
