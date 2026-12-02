# W28: absolute numerical context selection

Predeclared before execution: same32 videos, source-group folds, frozen CLIP/global DINO/spatial RP256 inputs and nearest-exemplar/background comparator as W27. Preserve451 GT segments/419 internal boundaries. No paid API calls, new model forwards, weight fitting or trainable head.

Retain all3,456 W27 relative-selection configurations unchanged. Add1,728 absolute selections: raw score floors0.50/0.55/0.60/0.65, only with HSV gate power0. The raw score n/(p+n) compares squared distances to eligible boundary and background examples. It is not a calibrated probability. A pooled-nearest ratio above0.5 means positive examples are closer; top3 pooling averages ratios. Local maxima need the declared1/3s minimum spacing; no duration budget or GT count is used by the absolute branch.

Total5,184 configurations;165,888 saved video/configuration conditions;663,552 outer query evaluations. Source-group excluded reference pools and training-only F1/IoU selection remain unchanged. Development-exposed cohort; no independent final evaluation claim. Existing relative controls must remain numerically identical. Numerical validation, independent interval matching and sampled original-frame review follow completion.

49 meaningful existing unit tests passed, including exact relative-control equivalence, absolute threshold response, no duration fill and flat-score behavior. Commit/push code and configuration before launch, results separately.
