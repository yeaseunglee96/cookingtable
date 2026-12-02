# Signed occupancy temporal motifs: preparation and preflight

Question: can ordered approach/hold/withdrawal shapes distinguish reviewed
boundaries from repeated within-action movement better than W51 absolute changes?
This is a new use of the audited W51 cache, not a new visual model or a verified
hand/tool detector. Warm/YCrCb/background component occupancy remains a scene proxy.

Preserve all 32 videos, 22 source groups, 451 human intervals and 419 boundaries.
Primary target remains +/-1 second one-to-one boundary F1 85%. No reference
boundary merging, relocation or density adjustment. Report precision, recall,
F1, FP/minute, same-policy interval IoU, density and action-frequency strata.
Any future +/-3 second diagnostic uses the same selected predictions. Repeated
development exposure remains explicit. Preparation is not a completed detector run.

## Fixed descriptor

At native index i, four adjacent bin means cover [i-2h,i+2h), where h is
fps*half_window_s/2, fps=4, half_window_s in {2,4}. Central timestamp is
(i-.5)/4. Incomplete edge contexts have a separate invalid mask and must not
be scored as motif candidates. Use color channels [1,2,3,5,6,7], background
[9,10,11], or mixed union. These are border/center/depth channels; full-frame
area is excluded to reduce static surface contamination.

Subtract each channel's mean over the four bins. Flatten in temporal order and
divide by max(L2 norm, .005*sqrt(dimension)). This cancels additive static
offsets while retaining direction and limiting near-static amplification. The
unordered ablation sorts each channel's four centered bin means before flattening;
it retains the same values/norm and removes temporal order. Neither transform uses
query labels, query boundary count, fitted weights, encoder updates or APIs.

## Fixed reference rule and score

For each outer fold and query, references exclude the entire outer fold and every
video in the query source group. This also applies when generating outer-training
query scores. Positive reference indices are the nearest native samples to the
reference human boundaries (earliest index in a tie), dropping incomplete contexts.
Negatives are complete-context native indices 0,4,8,... strictly more than 2 seconds
from every reference boundary. Do not move an edge positive to another index.
Empty banks fail explicitly rather than switching to query labels or another rule.

Pool positive examples and negative examples separately across allowed reference
videos. Take the mean of the three nearest squared Euclidean distances per class:
score=d_negative/(d_positive+d_negative), or .5 if denominator <=1e-12. Reference
video counts are not balanced in this first experiment; preserve this limitation
and compare frequency/density strata. Exact duplicate motifs are allowed and
documented. This is fixed nearest-example retrieval, not a trained classifier.

## Checks before a detector benchmark

1. Independent scalar bin means and exhaustive distance calculations on synthetic
   inputs; direction reversal, unordered ablation, static offsets, small signals,
   neutral ambiguity, invalid edges and source-group/fold exclusion.
2. Replay all 32 audited NPZ hashes. Independently compute every valid real-cache
   descriptor with direct bin sums (no producer prefix sums), all six view/order
   variants at both windows. Check input label hashes and all 128 reference pools.
3. Save commands, source commit and hashes, duration, outputs and failures. No new
   video decode, model forward or paid call in this preflight. It does not establish
   detection performance or semantic accuracy. Commit checked source before running.

A later benchmark protocol must freeze its mixture/threshold/spacing/cap grid,
keep old fold-specific controls, independently replay selected timestamps and
metrics, inspect original-video failures, and publish every condition including
failures. Do not infer improved F1 from a successful descriptor preflight.
