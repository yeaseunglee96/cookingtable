# Candidate location support,not detector performance

The fixed held-out query pools contain6807candidate timestamps for419human
boundaries across32videos. Maximum-cardinality1s matching supports404boundaries.
14references have no candidate within1s;the remaining unmatched count
also includes competition for candidate positions. Per-video graph matching is
independently checked by sorted1D greedy matching and saved witnesses.

If an oracle chooses only matched positions,precision is1 and relaxed best F1 is
98.17739976%. This ignores score ordering,spacing,caps and training selection.
It is a location-support ceiling,not a usable detector or evidence of generalization.
It does not bound new candidate generation or different references.

This ceiling exceeds85%,so missing candidate positions alone do not explain the
observed52.37% boundary F1. At least310TP are needed for85% even at
zero FP. The exact integer necessary frontier is saved in CSV. This does not imply
those TP/FP combinations are attainable by the current features or decoder.

Human density and label hashes are unchanged. This oracle diagnostic uses GT for
analysis only;never feed its matched positions/counts into a prospective score.
No new video decode,model inference,head training or paid API call.
