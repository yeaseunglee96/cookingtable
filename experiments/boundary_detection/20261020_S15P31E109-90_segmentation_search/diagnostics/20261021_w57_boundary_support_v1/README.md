# W57 boundary support audit

Posthoc diagnostic on published main/p/s F1-selected policies. Exact saved decoder replay; independent graph/greedy maximum-cardinality counts for anchors,positive-utility anchors and selected cuts. Perfect GT-assisted pruning ceilings are not detector results and cannot enter inference. Individual hit ranges account for all maximum-TP matchings. Structural categories describe nearby scores and selected times,not causal attribution. No new frame inspection,relabelling,inference or independent generalization claim.

| Policy | Candidate stage | Reachable GT | GT-assisted subset F1 ceiling |
|---|---|---:|---:|
| main | all_anchors | 404/419 | 98.177% |
| main | positive_utility | 230/419 | 70.878% |
| main | selected | 200/419 | 64.620% |
| p | all_anchors | 404/419 | 98.177% |
| p | positive_utility | 231/419 | 71.077% |
| p | selected | 204/419 | 65.490% |
| s | all_anchors | 404/419 | 98.177% |
| s | positive_utility | 232/419 | 71.275% |
| s | selected | 205/419 | 65.705% |

Structural per-reference counts:

{
  "main": {
    "selected_neighbor_certain_hit": 191,
    "all_nearby_scores_at_or_below_floor": 175,
    "selected_neighbor_matching_ambiguous": 18,
    "positive_candidate_without_selected_neighbor": 21,
    "no_anchor": 14
  },
  "p": {
    "selected_neighbor_certain_hit": 195,
    "all_nearby_scores_at_or_below_floor": 174,
    "selected_neighbor_matching_ambiguous": 18,
    "positive_candidate_without_selected_neighbor": 18,
    "no_anchor": 14
  },
  "s": {
    "selected_neighbor_certain_hit": 196,
    "all_nearby_scores_at_or_below_floor": 173,
    "selected_neighbor_matching_ambiguous": 18,
    "positive_candidate_without_selected_neighbor": 18,
    "no_anchor": 14
  }
}
