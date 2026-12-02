# Existing-policy routing/pruning feasibility:oracle bounds only

Same32development-exposed videos/419unchanged human boundaries. All values below use GT and are upper bounds,not detector performance. Hard routing chooses one whole saved policy per video. Pruning chooses arbitrary timestamp subsets from the exact union,ignoring scores,spacing and caps. Neither allows new timestamps.

| Fixed expert set | Policies | Exact hard-routing F1 upper | Union timestamps | Union maximum TP | Relaxed prune-only F1 upper | 85% possible under pruning relaxation? |
|---|---:|---:|---:|---:|---:|---|
| two_F1 | 2 | 55.2752% | 779 | 276 | 79.4245% | False |
| five_F1 | 5 | 58.0791% | 1209 | 309 | 84.8901% | False |
| ten_both | 10 | 58.7196% | 2174 | 345 | 90.3141% | True |

Exact rational fractional optimization agrees with an independent prediction-count DP. Every source policy metric row and union graph cardinality is independently checked by NetworkX and sorted1Dgreedy matching. Routing and matching witnesses are saved. This does not prove any deployable score can attain these bounds.

At least310TP are needed for85%even with0FP. Five F1-selected policies supply only309matchable boundaries,so hard routing or dropping cuts from those predictions cannot meet85%. Including IoU-selected policies supplies345matchable boundaries;the relaxed90.31%ceiling leaves mathematical room,but selecting those boundaries with few false positives remains unsolved. Do not use the oracle assignments/counts as prospective inputs.

These conclusions apply only to the listed published fixed policies,not all prior configurations,new timestamps or new features. They rule out routing alone as the complete85%solution while leaving boundary-level combinations worth testing. Human density remains fixed. No new model/encoder/head,inference,video decode or paid API call.
