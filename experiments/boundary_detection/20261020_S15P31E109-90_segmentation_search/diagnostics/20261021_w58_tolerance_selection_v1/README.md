# W58:separate training selection at1s and3s

Reuse the fully published W58classical-motion score curves and all4,556unchanged settings. For each original outer fold,select microF1 on outer-training queries separately at1s and3s;evaluate each selected policy at both tolerances. Preserve32videos/22source groups/451human segments/419boundaries and all original timestamps/density. No new encoder,head,API or feature experiment. Repeated development exposure and training-case feature reuse limit generalization.

| Selection tolerance | Evaluation tolerance | P | R | F1 | TP | FP | FN | Cuts |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| 1s | 1s | 52.4510% | 51.0740% | 51.7533% | 214 | 194 | 205 | 408 |
| 1s | 3s | 63.2353% | 61.5752% | 62.3942% | 258 | 150 | 161 | 408 |
| 3s | 1s | 50.6637% | 54.6539% | 52.5832% | 229 | 223 | 190 | 452 |
| 3s | 3s | 60.8407% | 65.6325% | 63.1458% | 275 | 177 | 144 | 452 |

At fixed1s evaluation,the3s-selected main policy adds44cuts,15TP and29FP relative to the original1s-selected policy. Higher recall therefore comes with more extra cuts;read precision,FP/minute and human-density strata alongside F1. The primary1sF185%target remains unmet and is never replaced by3s.

| Observed condition high | Select/evaluate | F1 | TP | FP |
|---|---|---:|---:|---:|
| hof_profile/augmented/uniform | 1s/1s | 54.2714% | 216 | 161 |
| mbh_profile/augmented/uniform | 1s/3s | 62.6478% | 265 | 162 |
| mbh_profile/augmented/uniform | 3s/1s | 52.5832% | 229 | 223 |
| mbh_profile/augmented/uniform | 3s/3s | 63.1458% | 275 | 177 |

Condition highs are posthoc descriptive comparisons across26saved policy scopes,not independent experiments or per-video routing rules. Report F1 from its own selection/evaluation row;do not combine tolerances or attach another policy?s IoU. Original1s choices/832selected arrays and145,792heldout count rows are replay controls. Full independent evidence covers every deduplicated cutset at both tolerances,all583,168query/config associations,36,448training ranks,208exact-rational choices,and selected utility optima. Completion must be established by the separate full numerical validation and actual sampled-scene publication records,not this table alone.

The source scores retain their original exclusion and distance-verification scope. No oracle pruning,GT timestamp edits,human-density count targets,new model/head or paid calls were used. Scene selection is posthoc and nominal per-reference changes require maximum-matching ambiguity bounds.

The actual posthoc scenes show a certain3s loss at the29s egg-addition boundary and a nominal,assignment-sensitive gain at the36s onion-cooking boundary. Both newly nearby cuts in the latter example remain outside1s. See scene_review/review.md and its maximum-matching bounds;these are sampled contexts,not new humanGTreview or causal attribution.
