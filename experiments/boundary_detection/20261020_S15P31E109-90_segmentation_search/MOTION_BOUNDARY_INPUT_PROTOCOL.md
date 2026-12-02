# Motion boundary input preparation before a detector search

This stage requires the full classical-motion native publication,including the
32-video original-gray/flow replay. A one-video math pilot is not a substitute.
MotionBoundaryInputs must fail if that guard is absent or invalid;no fallback to
an incomplete cache or to another representation/model is allowed.

Use the original W36 archived candidate positions,32videos/22source groups,
451human segments/419boundaries and four outer folds. New motion descriptors are
the6profile/contrast views with0.5/1/2shalf-widths frozen in the temporal protocol.
They share96raw whole-video unlabeled normalizers;the two forms do not count as
independent raw normalizers or independent experiments.

Only outer-training GT creates event banks. For each original canonical event use
its exact center and feature alternatives at[-.5,0,.5]seconds within video support;
do not move the GT or give one jittered event three votes. Keep original nearby
human events distinct even if some feature centers coincide. Uniform background
centers1,3,5,...and proposal backgrounds must be strictly more than2+1e-9sfrom
training GT. A proposal-empty bank may fall back to uniform;record it. A fully
empty local background is not silently reclassified as positive or negative.

For each outer fold/query,exclude that whole outer fold and the query source group
from references,including outer-training selection queries. Independently reread
all128archived anchor arrays/reference pools and rebuild96training banks from
the human metadata. Compare exact memberships,indices and all exclusions. Reading
label/media hashes does not authorize using heldout GT to construct a case bank.

Before scoring a detector,rebuild all2304candidate descriptor tables and1728
training-bank tables (4032total) by independent sparse time-cell overlap and
independent normalizers. Both chronological profile and locally centered contrast
must be checked at exact arbitrary feature centers,not interpolated score samples.
Record center/value hashes,counts,dimensions,and maximum float64 error;require
<=1e-9. Check native-cache/source/label/media immutability. Keep source/protocol
committed before actual execution and preserve failures/partial artifacts.

Also check288distance panels:4folds x6views x3windows x4case modes. Choose the
minimum-anchor query per fold without looking at labels/performance,then up to5
fixed evenly indexed candidate rows. Compare Gram-form squared distances against
direct SciPy distances;augmented positives minimize over alternatives within each
canonical event before nearest3events. Exact positives and uniform/proposal
backgrounds use nearest3cases. Require direct-distance/nearest-mean error<=1e-9.
These sampled panels are not an exhaustive future score-curve audit.

No detector grid,predictions,F1,IoU,new trained head/encoder,new neural model or
paid API is part of this preparation. Later detector settings/control replay need
their own frozen protocol and independent full-score/matching/selection checks,
density/exact-string-frequency diagnostics and actual scene review. Preserve the
human density rather than merge labels or fill quotas. Primary1sF185%remains unmet;
the prior observed F153.6408%and separate-policy IoU60.3761%stay unchanged.
