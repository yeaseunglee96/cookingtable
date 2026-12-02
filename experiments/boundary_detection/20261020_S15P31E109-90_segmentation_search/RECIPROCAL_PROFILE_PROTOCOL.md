# Reverse-neighbor-supported reference retrieval: preparation

Motivation: W52 original-frame review distinguishes genuine within-action detail,
quiet-state onsets,and missed visible additions. W2 already tried raw motion
onset/offset;W49 tried scored-candidate run starts/peaks. Merely adding those again
does not constitute a new method. The next hypothesis addresses repeated matches:
a reference boundary motif can be moderately similar to many query moments while
only a few are its best correspondences in that query. This remains unproven.

Use frozen W42 joint75 descriptors only:136 dimensions,activity/content squared
metric weights .25/.75,4fps,2/4s profile windows. Same fixed positive/negative banks,
uniform/proposals negatives and original128 group/fold-excluded reference pools.
No new feature model,training,trainable head,API call or video decode. Do not use
query boundaries,labels or counts to derive scores. Whole unlabeled query features
are available for this offline method. Query frames are not temporal ground truth.

For query vectors Q,allowed positive templates P and negatives N,calculate float64
squared Euclidean distances. Original one-way score averages the nearest k=3
distances in each class and uses dN/(dP+dN),neutral .5 if total<=1e-12.

For reverse-k in {1,3,7},a positive template supports query frame i only if D(i,p)
is at most its reverse-k-th smallest distance over all native query frames,plus
1e-12. Retain all ties rather than arbitrarily choosing earlier query times.
Require min(3,number of pooled positives) supported positive templates;otherwise
score0. For supported rows,average exactly that many nearest supported positive
distances. Negatives keep their one-way mean-nearest distances. Supported0/0 is
neutral .5. A full-query reverse rank reproduces the one-way result. Requiring the
same number of templates prevents a single surviving exact template from silently
changing the estimator's denominator and boosting scores.

The kernel uses SciPy direct squared distances. Independently verify scalar
distance sums,complete sorting,reverse eligibility,tie/neutral behavior,short
banks,query permutation and additive translation. Filtered scores cannot exceed
the corresponding one-way score;this can reduce recall as well as false positives.
Contiguous nearby query frames occupy reverse ranks,and repeated legitimate actions
may be suppressed. Do not call the scores probabilities or claim semantic accuracy.

Before a detector benchmark,run actual cached-data checks:verify cache provenance,
original group/fold exclusions,one-way numeric agreement with W42 stored native
curves,and sampled reverse distances/support against independent direct arithmetic.
Record source commit/hashes,commands,duration and failures. Preserve original
human451segments/419boundaries,including same-label consecutive splits.

Freeze a matched one-way/reverse1/reverse3/reverse7 comparison before detector
metrics,with old fold-specific F1/IoU controls and operating-point controls. New
thresholds/windows/mixtures must be chosen only within the outer-training fold.
Primary target remains +/-1s one-to-one boundary F1 85%;same selected +/-3s results
are diagnostics. Report P/R,FP/minute,macro F1,same-policy interval IoU,density and
frequency slices,matching-assignment ambiguity and original-video failure review.
Repeated development exposure is explicit;preparation is not a completed detector.
