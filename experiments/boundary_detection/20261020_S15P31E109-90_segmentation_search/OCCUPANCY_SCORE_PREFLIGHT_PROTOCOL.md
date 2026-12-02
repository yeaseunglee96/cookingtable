# Occupancy motif score preflight

Use the committed signed/unordered descriptor and bank protocol, without tuning
it on observed scores. Every fold/query uses only the previously verified
reference pools. Three-nearest positive and negative squared distances are pooled
separately; the negative-distance ratio is the new boundary score. No fitting,
new model inference, video decode or paid call.

Calculate all 128 fold/query pairs times 3 views times 2 orders times 2 windows:
1,536 native score curves. Preserve them for a later benchmark. Complete-context
scores are interpolated only inside their native support interval. A pure motif
cue is zero outside support; a later mixture retains the frozen baseline outside
support. This prevents missing edge context from suppressing inherited boundaries.

Independently check three native complete-context samples per curve: first,
middle, last (4,608 samples in total). Use direct squared vector subtraction and
full sorting of every allowed positive/negative template, not the producer's dot
product/partial partition. Independently rebuild source descriptor samples using
direct bin means for these query samples and all template indices used in these
checks. Descriptor hashes for all 384 tables must still match full-cache preflight.

Recompute every candidate interpolation with explicit neighboring-index weights
and support checks. Check 0/.25/.5/.75/1 mixtures against direct arithmetic and
unchanged baseline values outside support. No detector score, F1 or improvement
claim is produced by this preflight. Record max errors, neutral-score behavior,
input/output hashes, exact execution code commit, duration and actual failures.

Use two numerical CPU threads, no parallel model jobs. The later detector grid
and selection protocol must be committed before inspecting its metric results.
