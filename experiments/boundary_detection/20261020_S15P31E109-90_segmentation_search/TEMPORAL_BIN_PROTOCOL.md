# Signed temporal-bin feature preparation

Motivation: published W56 observed conditional F1 53.6408% still misses clear short
egg/sauce additions and serving transitions. Useful internal action cuts and quiet
cuts coexist. These scenes motivate a hypothesis about brief local events;they do
not establish a causal explanation or justify changing human boundary density.

Reuse only the published projected DINO tile-state cache
`20261020_dino_projected_set_states_v1`,same32videos/17762frames at2fps. No labels,
new frame decoding,encoder forward,trainable head or paid API. Historical encoder
usage remains separately linked. Parent media manifests contain no human labels.

Use positioned512,sorted512 and global_projected32 views. For each view retain the
previous exact whole-video unlabeled time-weighted centering and scalar RMS rule.
At center t and fixed half-width w in1/2/4seconds,average the piecewise-constant
features in three equal bins bounded by t+[-w,-w/3,w/3,w]. Subtract the mean of the
three bin means and concatenate in time order,dividing by sqrt3. Dimensions1536
for both tile views and96for projected global. These are signed appearance changes,
not calibrated action probabilities or semantic recognition.

Outside the observed video support,extend the first/last feature constantly. Do
not move timestamps,discard near-end labels or shorten individual time bins. Record
how many native centers need edge extension. No GT is used in this transform. A
constant sequence has zero contrasts,including at edges. A short transient can
differ from another sequence with the same whole mean. Signed time order is retained;
local centering removes absolute window-constant appearance. Future unit-shape
normalization could amplify quiet noise and is not assumed beneficial here.

Prepare all native2fps centers and preserve their exact parent timestamps. The
same kernel supports arbitrary candidate/exact training-reference times;native
preparation does not yet validate an inference adapter or endorse score interpolation.
No detector grid,F1 or reference exemplars are selected during this preparation.

Independently rebuild every native feature using sparse cell-overlap weights and
edge-extension mass,without production prefix sums or integral lookup. Recompute
normalizers independently from parent float32values. Verify every row weight sums
to one,all coordinates within1e-7absolute float32 serialization tolerance,and scalar
fsum samples on irregular timestamps. Report actual maximum errors and all failures.
Native caches are local/regenerable NPZ;code,metadata,actual logs and checks are shared.

This is offline symmetric context with up to4seconds lookahead,not a causal robot
controller. Subsequent nonparametric boundary-template research must freeze its own
bank/negative sampling/grid,exclude query outer fold/source group,and preserve
training-label reuse/development-exposure caveats. No new detector is claimed here.
