# Ordered segment-template comparison

The first whole-interval energy uses a mean/squared-norm occupancy representation.
It does NOT distinguish order within an interval when equal-duration feature cells
are permuted. The global cut path is ordered in time,but that alone is not evidence
of action-order recognition. Retain it as the whole-span control.

Compare two fixed chronological halves. Each reference segment retains its original
duration and two centroids,one for each half of its observed feature span. Query
interval halves are split at the exact temporal midpoint,using the same cached
piecewise-constant cells and whole-video normalization. Cost is the sum of weighted
squared residuals to the corresponding first/second template halves,plus the same
fixed log-duration penalty. Choose one complete template pair;do not independently
mix first and second halves from unrelated segments. No warping or new timestamps.

The matched label-free control analytically fits a mean to each query half;it can
explain more within-segment variation than the single-mean control,so keep both
instead of attributing every change to labels or order. The same global path and
genuine anchors will be used. Query-fold/source-group exclusions remain identical.

Numerical gates include a time-reversal example:whole-span costs stay equal while
ordered matching changes,plus all tiny fractional-span costs by direct subtraction.
This is only fixed phase sensitivity;it is not verified semantic action recognition.
Before detector metrics,rebuild all96ordered training banks and verify one fixed
held-out query per fold,all its interval tables,with sampled independent direct
half-residuals and unchanged source hashes. No new encoder,head,training or paid calls.
