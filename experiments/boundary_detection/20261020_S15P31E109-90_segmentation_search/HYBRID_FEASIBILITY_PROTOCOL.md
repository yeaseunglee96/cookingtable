# Existing-policy hybrid feasibility:oracle diagnostics only

Before running a density router or boundary-voting search,measure the limits of
three fixed expert sets:old W42and W53reverse1 F1-selected policies;old plus W53
one_way/reverse1/reverse3/reverse7 F1 policies;all five families with both saved
F1-selected and IoU-selected policies(ten policies). Preserve all input hashes.
Same32videos/22source groups/451human segments/419boundaries;fixed1s one-to-one matching.

Hard routing chooses one complete saved prediction vector per video. Maximize the
global micro F1 exactly,not mean/local-video F1. Use rational fractional programming
with a zero integer residual certificate,and independently use prediction-count DP
retaining the maximum TP for every total prediction count. Save both witnesses and
frontier. Exhaustive synthetic routing must agree with both algorithms.

For each expert set,take the exact timestamp union per video. Independent NetworkX
maximum-cardinality matching and sorted1D greedy matching must agree. Save matching
witnesses. An oracle may drop every unmatched prediction,so the relaxed best F1 is
2TP/(TP+419). This ignores spacing,caps,score ordering and representativeness.
No timestamp movement is allowed in this particular bound;new timestamps are not
bounded. Do not generalize a five-policy bound to all prior configurations/methods.

All routing and pruning use GT and are oracle upper bounds,not usable detectors,
new prediction results,independent final evaluation or evidence that85%is achieved.
Never feed oracle choices,matching witnesses or GT counts into prospective scores.
The exact85%=17/20 inequality is23TP-17FP>=17G;at least310TP are necessary with0FP
when G=419. This diagnostic may rule out particular routing/pruning-only proposals,
not other combinations or localized features. No model,API,head training or frame decode.
