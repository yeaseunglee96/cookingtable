# Boundary-level score-case matching:fixed preparation

The existing-policy feasibility audit rules out hard video routing alone as a
complete85%solution. Five F1-policy timestamp unions cannot reach85%even with GT
pruning;including IoU-policy evidence leaves a relaxed90.31%ceiling. That is not
a detector result. The next hypothesis is nonlinear boundary-level matching of
confidence patterns,using only frozen published scores and fixed case distances.

No new encoder,trainable head,parameter optimization,API call or frame decode.
This does use labelled training cases,as previous fixed exemplar retrieval did;
do not describe it as label-free learning. Inference inputs are unlabeled query
score patterns. Euclidean weights,centering rules and neighbor counts are fixed.

## Fixed score descriptors

Use W53's16native score channels:method one_way/reverse1/3/7 xwindow2/4s xnegative
uniform/proposals. Add two current-anchor frozen W42final F1/IoU control scores.
Point descriptor has18channels. Context descriptor concatenates three18channel
blocks at native offsets[-1,0,+1]seconds;the two base scores are CURRENT-anchor
values repeated in each block. This preserves the base/native channel weighting
and avoids inventing base scores inside long proposal gaps. Native channels use
linear interpolation with endpoint clamping,the same numerical convention as
the existing score caches. These are score contexts,not verified physical events.

For each descriptor compare raw values with per-query,column-median subtraction.
Medians use unlabeled candidate rows,not uniformly sampled time or GT counts.
Divide by sqrt(dimension),so squared Euclidean distance is mean squared channel
difference. No fitted projections,feature weights or neural classifiers.

## Labelled cases and exclusions

For outer fold f,construct cases ONLY for videos outside f. Positives are unique
nearest candidate indices to reference GT boundaries,only within1s. Never move an
unreachable reference to another candidate. Multiple references may share a case
index;record deduplication without merging the human evaluation labels. Negatives
sample2s target times at nearest genuine candidates within1s,then require strict
distance>2s from every reference boundary. Deduplicate indices. Missing class cases
are reported,not invented. All451human segments/419boundaries stay unchanged.

For each query,pool cases only from outer-training videos outside its source group.
The underlying W53score channels for every video are taken at this SAME outer fold f,
never from a different fold's held-out table. Thus held-out-fold labels are excluded
from both first-stage references and second-stage cases. Outer-training channels
and expert settings were built using outer-training labels,and training-case
feature values may indirectly depend on other training labels. Training selection
scores can be optimistic;do not claim a nested leave-group-out validation within
that training set. The untouched outer fold remains the assessment split,within
an already development-exposed cohort. No held-out query labels/counts enter scores.

Nearest distance ratio is d_negative/(d_positive+d_negative),neutral .5 at total
<=1e-12. Compare pooled3nearest cases with source-group minimum distances followed
by3nearest groups per class. Groups are balanced independently for positives and
negatives;they need not have identical class case sets. Duplicating cases in one
group must not create extra group votes. Ratios are not calibrated probabilities.

## Preparation checks,not a detector result

Verify scalar descriptor interpolation/centering,constant-context weighting,
reference-case margins,short/empty per-video classes,scalar neighbor distances,
group duplication invariance and neutral cases. Replay source publication/score
hashes,all128same-fold query inputs and96outer-training case banks. Independently
reconstruct all512descriptor tables and case indices;verify reference source-group
and held-out-fold exclusions. Pilot one fixed query per outer fold,and compare
pooled/grouped ratios with independent direct-distance samples. Record actual
source commits,commands,usage,duration,failures and skipped case counts.

Only after these pass freeze a detector grid and selection/review protocol. Target
remains +/-1s one-to-one boundary F185%,with same-policy interval metrics and both
density/frequency strata. Do not feed feasibility-oracle choices into the matcher.
