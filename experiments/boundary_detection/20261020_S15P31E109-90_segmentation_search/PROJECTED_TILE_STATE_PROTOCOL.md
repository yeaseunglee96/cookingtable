# Fixed projected tile-state preparation

This preparation is motivated by W54 sampled small-action/quiet-state errors,
before W55 detector metrics are available. Preserve the active W55 run unchanged.
No new detector run or performance improvement is claimed from these features.

Use only the published full-frame letterbox DINO attempt2 cache,32videos/2fps.
No labels,GT counts,decoder,encoder forward,new learned head or paid call. Historical
source extraction usage remains recorded separately. The cache already contains
16normalized tile vectors and a normalized global mean for each frame.

Renormalize cached vectors in float64 after serialization. Draw one fixed Gaussian
projection(768x32,PCG64/default_rng seed90,entries divided by sqrt32),without fitting
to pixels,labels or scores. Retain its exact CSV and binary-array SHA. Project each
tile to32coordinates. Compare positioned16x32 coordinates against the same values
sorted across16tiles independently per coordinate. Flatten rank/position then
coordinate,and divide by sqrt16. The sorted view is invariant to reordering the
tile list;this is not proven real-image translation invariance or object semantics.

Also retain the32projected global-mean coordinates. Original global means pool raw
patch vectors before normalization;tile vectors normalize regions individually.
Thus global-vs-tile comparisons mix pooling and normalization. Positioned/sorted
views are the matched pair. Signed projected values retain appearance directions
that scalar change-magnitude profiles discard,but are not calibrated class scores.

Tests use scalar fsum,explicit rank reconstruction,positive-rescaling/list-permutation
checks and a toy pair with identical global mean but different tile occupancy.
Real-data validation independently recomputes every projection via einsum and every
rank via partition;check float32 serialization error and sample scalar dot products.
Preserve all timestamps/source hashes. Features are numerical preparation only,
not human annotation,semantic action labels or a substitute for original-frame QA.

Derive and verify with one numerical thread while W55 uses its own two threads.
Record this overlap;wall times are execution records,not isolated latency benchmarks.
