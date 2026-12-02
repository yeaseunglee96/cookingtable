# Exact-time classical motion descriptor preparation

The label-free native HOF/MBH extraction and original-video replay are a separate
preparation;this document does not replace their publication gate. W57 and its
negative result remain preserved;primary1sF185%is unmet. No new detector result,
trainable head/encoder,new neural model or paid API is authorized by this document.

Freeze6descriptor views:hof_contrast,hof_profile,mbh_contrast,mbh_profile,
joint_contrast,joint_profile. Raw native feature dimensions144/256/400 come from
the fixed positioned4x4motion cells. Half-widths0.5/1/2seconds target short local
events;they are feature context,not output timestamp shifts or required cut spacing.

For each video/raw view use the shared FeatureMoments whole-video unlabeled
time-weighted center and scalar RMS;variance<=1e-12uses scale1. Native samples
keep their stored index/4timestamps. Treat each descriptor as a sampled value held
from its nominal time to the next,with the last held to declared duration. Extend
first/last normalized values constantly outside support. This explicit numerical
sampling convention does not identify the two-frame flow with an instantaneous
physical event or establish exact decoderPTS. Move no labels/candidate timestamps.

At arbitrary center t,integrate3equal bins over[t-w,t+w]. Profile concatenates the
3normalized bin means in chronological order/divides by sqrt3. Contrast subtracts
their local mean before concatenation/division. Profile retains local motion level
and direction;contrast emphasizes change. Neither form is assumed superior or a
semantic action probability. Context is offline,up to2seconds future lookahead.

Commit source/protocol before actual math tests or pilot. A first-media-ID pilot
may use one completed immutable native cache before full32-video publication,
explicitly as label-free math/replay preparation only. Compare every native center
and5fixed off-grid centers per18view/window combinations. Rebuild time-weighted
normalizers independently and use separate sparse cell-overlap integration,not
prefix sums;require absolute float64 descriptor error<=1e-9. Preserve source/cache
hashes,counts and failures. No query GT/candidate selection/F1 enters this pilot.

A real boundary input adapter must require the full native publication first.
Then separately verify all candidate/exact training-event descriptors,training-only
canonical event banks,query-fold/source-group exclusion and inherited controls.
Keep jitter alternatives as one event and exact original human density. A later
detector grid/selection requires its own frozen protocol,full-cohort one-to-one
matching,density/frequency diagnostics and actual scene review. This preparation
does not certify those later stages or relax the85%goal.
