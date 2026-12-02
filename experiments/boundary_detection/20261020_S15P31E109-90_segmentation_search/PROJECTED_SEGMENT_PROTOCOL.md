# Projected segment preparation before the next detector search

W55 is published; main boundary F1 51.58%, observed conditional F1 53.32%,
primary one-second 85% target unmet. Exact GT-assisted whole-output routing over
the fixed W55 grid cannot exceed66.34%; no oracle decisions enter this adapter.

Use only the published frozen projected-tile cache: positioned512, sorted512,
global_projected32 dimensions, same32 videos/22 source groups and original four
outer folds/451 human segments/419 interior boundaries. Do not alter historical
W55 source, outputs, timestamps, density or evaluation definitions. No new model,
head, decoding, paid call, or extra labels. Historical encoder usage stays linked.

The three views use independent whole-video, unlabeled time-weighted centering
and scalar RMS normalization, exactly the prior piecewise-constant moment rule.
Reference templates are whole/ordered-half averages of original human intervals
on outer-training videos only, excluding the query source group. Original label
times/durations are retained; observed feature support clips at most the existing
1ms end-rounding allowance. No test/query GT templates enter inference. Training
reference-label reuse and repeated development exposure remain limitations.

Before detector metrics, independently verify all32 normalizers and96 banks per
view by explicit cell/interval overlap weights; check all128 reference pools and
all original times/durations. Verify ordered-half centroids independently. For
each video/view, use fixed short beginning/middle/end diagnostic intervals and
compare whole/ordered query energies and training-template energies (duration
weights0 and0.25) with weighted direct squared Euclidean distances via SciPy.
Check exact old anchor arrays remain untouched. These diagnostics produce no
detector predictions or F1 and do not choose a view from GT performance.

The next grid will compare the matched positioned/sorted views with the projected
global control. Tile-list permutation invariance does not imply physical image
invariance or semantic object recognition. Global-vs-tile differences also include
the upstream pooling/normalization difference. Do not claim a pure pooling effect.
