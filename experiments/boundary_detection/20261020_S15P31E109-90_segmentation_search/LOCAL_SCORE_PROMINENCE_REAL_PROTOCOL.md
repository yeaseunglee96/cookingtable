# Saved-score arithmetic pilot

Require the published W59 result and passed synthetic local-score math receipt.
Use its saved heldout gated scores and unchanged W36anchors. In each original
fold choose the actual heldout query with fewest anchors,tie by video ID. The
selection rule uses no label times,counts,density,text or performance. Read video
duration only for numerical score-hold clipping;do not decode video or run encoders.

Four queries x8views x3feature widths x4positive/negative bank modes=384saved
score arrays. At fixed radii2/5/10s compare all1152transformed arrays,and their
baselines/deviations,with independent scalar interval integration and weighted
quantile. Record actual coordinate counts and input/output array hashes. This
is a full check of those four panels,not all128outer-query panels or new distance
reconstruction. Absolute tolerance1e-12. Preserve failures and use a new output.

No selected decoder,parameter search,P/R/F1,label matching,new detector result,
new trainable head or paid call. Actual performance and85%remain unproven. W60
original checks/postprocessing and frozen sources remain unchanged. Commit this
source/protocol and import closure before actual-data execution.
