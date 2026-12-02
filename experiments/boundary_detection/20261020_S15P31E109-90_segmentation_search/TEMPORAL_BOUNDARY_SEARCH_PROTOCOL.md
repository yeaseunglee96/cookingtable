# W57: exact-time signed temporal boundary scores

The56completed runs leave the primary1s one-to-one boundary F185%goal unmet.
W56 main53.5802%,observed conditional53.6408%;the small gain's descriptive interval
includes zero. Keep all original32videos/22groups/451segments/419boundaries,four
outer folds and archived candidate anchors. No timestamp/density/GT count changes.

Before detector metrics freeze2288settings:2exact inherited joint75 controls,
18uncapped old-score regrids,and3views x3half-widths x2positive modes x2negative
modes x7score mixtures x3floors x3spacings=2268new settings. Views positioned,
sorted,global_projected;half-widths1/2/4seconds;positive exact or min-over-jitter
canonical event;negative uniform or proposals. Pure cue weight1 appears once;
each of the2frozen base objectives has cue weights0.25/0.5/0.75. Floors0.35/0.5/0.65,
spacing0.5/1/2seconds. New policies have no count cap;inherited caps/ties remain exact.

Only the independently published exact-time input preparation is admitted. Compute
float64 distances to the union of permitted training-case vectors,then nearest3
canonical positive events and nearest3background cases. For augmented positives,
minimize over the fixed[-.5,0,.5]samples within each original event before selecting
nearest3events. Never count one augmented event three times. Score n/(p+n);if total
<=1e-12,use neutral0.5. Use exact candidate-time descriptors,not interpolated scores.
Combine by the fixed convex weights and maximize positive(score-floor) utility under
spacing with the historical decoder. No oracle count/locations enter inference.

Every reference is outside the query's outer fold and source group. Canonical
training-event times remain original GT;augmentation changes features only. Whole-
video normalization and symmetric4slookahead are offline/unlabeled. No new decoder
frames,encoder/model/head or paid API. Prior extraction usage remains linked.
Training-feature label reuse makes training rankings potentially optimistic;repeated
development exposure is explicit and no independent-generalization claim is made.

For each outer fold precompute9representation/window query groups,then rank settings
on outer-training query metrics only. Retain both F1-selected and separate IoU-
selected policies,plus training-selected restrictions for12view/positive/negative
conditions(window/mix/floor/spacing tuned inside each)and regrid. Each new restriction
has189settings. Planned73216heldout rows,292864outer-query evaluations,1152raw mean
records/4608candidate cue arrays,64main/832conditional rows. Report all settings.

Prelaunch:6existing math tests,ratio/neutrality check,64exact inherited control arrays,
and independent full-candidate mean/score comparisons for one label-blind minimum-
anchor query per each4folds/all9representations.288new positive-utility path optima
must agree with a separate optimizer. No new GT performance metrics in the pilot.
Commit all sources/settings before actual tests/adapter/producer execution;preserve
failures and never restart due to observation timeout.

After success independently rebuild all heldout mean/score curves and sampled
training curves,check every heldout prediction's decoder utility,selected global
optima,cardinality/interval matching,ranks and unchanged inputs. Then retain actual
original-frame review for main,positioned/augmented/proposals,and sorted/augmented/
proposals (8sheets each). A different observed point-high condition needs explicit
posthoc review too. Keep density/exact-text-frequency slices,macro-video F1,FP/min,
same-policy IoU/symmetric IoU,3s diagnostic without retuning,and uncertainty.
