# W58 classical motion-event boundary search

Before detector metrics freeze4556settings:2exact inherited joint75controls,
18uncapped old-score regrids,and4536new settings. Same32videos/22groups,
451human segments/419boundaries,four original outer folds and archived anchors.
Move/merge no human labels or output timestamps;new policies have no count cap.

New views are hof_contrast,hof_profile,mbh_contrast,mbh_profile,joint_contrast,
joint_profile,each at0.5/1/2shalf-widths. The two forms share raw normalizers;
profile retains local motion level/direction,contrast keeps signed temporal change.
Classical flow is estimated image motion,not verified hand/object dynamics.
The fixed left-held sampling convention is in the temporal protocol;offline future
context reaches2seconds. No causal-controller or end-to-end robot latency claim.

Require full native feature publication and full exact-time input preparation.
Only source-group/outer-fold-excluded training events/backgrounds enter retrieval,
including outer-training selection queries. Nearest3canonical positive events and
nearest3backgrounds use n/(p+n),neutral0.5when total<=1e-12. Positive alternatives
at[-.5,0,.5]are min-over-jitter within one original event,not three votes. Negative
modes are uniform/proposals;positive modes exact/augmented. No query GT/count use.

For each view/window/positive/negative form use pure cue weight1once,or either of
the2frozen base objectives with cue weights0.25/0.5/0.75 (7mixtures total). Floors
0.35/0.5/0.65 and spacing0.5/1/2seconds maximize positive boundary utility with the
unchanged historical decoder. The grid has6x3x2x2x7x3x3=4536new settings plus20old.
Keep24new view/positive/negative restrictions of189settings each,and old regrid18.
They are saved restrictions,not independent methods or equal-grid causal effects.

Outer-training queries rank each setting separately for1sboundary F1and interval
IoU. Preserve main automatic selection and all25restrictions. Planned145792heldout
rows/583168outer-query evaluations,2304raw curve records/9216cue arrays,
64main/1600conditional selected rows,36448rank rows/208choices/52summaries.
Training-label feature reuse and repeated development exposure remain explicit;
this is not an untouched final generalization cohort.

Before producer execution:3grid tests plus the inherited ratio/neutrality test;
64exact inherited control arrays;label-blind minimum-anchor query per4folds/all18
view/window groups,independent full-candidate direct distances/event grouping and
ratios (288mean/288score arrays),and576independent positive-utility decoder optima.
Commit sources/config before actual tests/pilot/producer. Preserve failed logs and
partial runs;never restart because an observation times out.

Afterward independently rebuild every heldout score curve and sampled training
curves,check all output constraints,selected optima,boundary/interval matching,
ranks and unchanged inputs. Report macro-video F1,FP/min,symmetric/same-policy IoU,
density and exact-label-string-frequency recall/assignment ranges,and fixed3s
diagnostics without retuning. Class precision/F1cannot be inferred for unlabeled
unmatched cuts. Use descriptive paired group uncertainty with fixed selections.

Predeclare8original-frame case sheets each for main,joint_contrast/augmented/
proposals(shortp),and joint_profile/augmented/proposals(shorts). Inspect a different
observed F1-selected conditional point high separately and mark it posthoc. Record
useful internal actions,quiet extras,timing shifts and one-to-one competition
without treating all additional detail as bad or changing human density.

New neural model/encoder/head training or forwards and paid APIs remain0. Native
classical extraction/replay and older frozen encoder usage are separately recorded.
Primary1sF185%is unchanged and unmet before W58;prior observed53.6408%F1and
separate-policy60.3761%IoUremain the highs. Feature/preflight completion is not
detector success,and a negative benchmark must be preserved rather than hidden.
