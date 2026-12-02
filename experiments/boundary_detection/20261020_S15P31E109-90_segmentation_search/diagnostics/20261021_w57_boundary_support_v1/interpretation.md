# Score support interpretation

This is a retrospective diagnostic on three already-published W57 F1-selected policies, not a new detector benchmark or video inspection.

All6,807 unchanged anchor timestamps can match404/419 references one-to-one within1s. Fourteen reference boundaries have no nearby anchor;the fifteenth cardinality deficit involves competing references rather than an additional absent-neighbor case. Counts of nearby anchors alone are therefore not recall.

At the exact fold-selected score floors, positive-utility support can match only230,231 and232 references for main,p,s. Even perfect GT-assisted removal of every false positive yields F1 ceilings70.878%,71.077% and71.275%. These are ceilings restricted to those candidate sets,not attainable detector claims or bounds on all thresholds/features. Changing spacing alone while retaining these floors and scores cannot reach85%.

There are175,174 and173 reference boundaries respectively with nearby anchors but no score strictly above the chosen floor. Conversely21,18 and18 references have positive candidates but no selected neighbor. Another18 references per policy have matching-dependent individual hit assignment. These structural counts must not be called independently recovered/missed labels or causal feature effects.

Next research should evaluate improved scores or score calibration together with selection, preserving original GT timing/density. Existing W36 query calibration already explored global/local temporal midranks; simply repeating that transform is insufficient novelty. W58 classical-motion and W59 motion-gated appearance evaluate new inputs to the score. Inspect their independently verified results before selecting a further score formulation. Ground-truth oracle support and state categories must never choose per-video thresholds or cuts at inference.
