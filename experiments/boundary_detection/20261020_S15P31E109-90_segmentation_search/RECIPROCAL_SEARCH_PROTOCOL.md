# W53: fixed one-way versus reverse-supported profile scoring

Primary question:whether suppressing templates that prefer other moments of the
unlabeled query improves boundary precision/recall tradeoffs at fixed human density.
The kernel and four-query pilot are specified separately. No detector result yet.

Freeze config before detector metrics. Four matched methods:one_way,reverse1,
reverse3,reverse7. Each has2profile windows x2negative modes x7mixtures x24operating
points=672settings. Seven mixtures are .25/.5/.75 new cue weight against each of
two frozen W42 objectives,plus one pure cue. One-way is a matched unfiltered cue,
not simply the frozen final policy. Its native/candidate values are replayed
exactly from W42 after direct-distance agreement checking. Reverse scores use the
same frozen136-dimensional joint75 descriptors and fixed exemplar banks.

Also include2frozen W42 controls and48old-score operating-point regrids:total2738
settings,87616held-out prediction rows,350464outer-fold/query/config evaluations.
Save all outputs and equivalent predictions. Independent restrictions are each of
four matched methods and regrid (five restrictions,320selected rows),plus64main
selected rows. These are subordinate selections,not independent model runs.

Same32development-exposed videos/22source groups/451human segments/419boundaries
and original four group folds. Every reference pool excludes the outer fold and
query source group,including outer-training query evaluation. Query GT/counts
never enter score generation. Select F1 and interval-IoU objectives separately
using only outer-training metrics with stable configuration-ID ties. Preserve
every original reviewed split,including consecutive identical labels.

Use the existing exact positive-utility floor/spacing/cap selector,with floors
.35/.45/.5/.55,spacing .5/1/2s,and no cap or ceil(duration/60*6). No query GT count.
All native scores use original4fps descriptor times;linearly interpolate to the
unchanged candidate anchors. Interpolated scores are numerical approximations,
not proof of reverse eligibility between native frames. The reverse rule retains
all ties. Its restrictive support may lose repeated legitimate events;report it.

Target remains +/-1s one-to-one micro F1 85%. Report P/R,F1,FP/minute,macro-video F1,
same-policy interval IoU,density and exact-label-frequency strata. Fixed-selected
+/-3s metrics are diagnostics only. Use maximum-TP matching-assignment sensitivity
for frequency counts;do not infer class precision/F1 for unlabeled false positives.

Preserve source commits/hashes,input/cache provenance,all native/candidate curves,
training rank tables,actual usage,failed attempts and original-frame reviews.
Validate old one-way curves and old64endpoint controls,all candidate constraints,
selected utility optima,matching and interval metrics. Inspect main and predeclared
reverse3/reverse7 errors. No model inference,encoder/head training,API call or
video decode during score/search stages;original-frame QA later decodes frames.
No independent final-evaluation or semantic-accuracy claim. The relaxed candidate
support ceiling98.18% is an oracle diagnostic,not measured detector performance.

Use short log basenames to avoid the W52 Windows260-character path failure.
