# W59 boundary support audit

Posthoc diagnostic on published main/p/s and explicitly posthoc r F1-selected policies. Exact saved decoder replay; independent graph/greedy maximum-cardinality counts for anchors,positive-utility anchors and selected cuts. Perfect GT-assisted pruning ceilings discard decoder spacing/cap and all false positives,so they are optimistic upper bounds,not detector results or inference inputs. A low ceiling applies only to the frozen score/floor of that policy;new cues or thresholds may differ. No query GT density/count/timing enters inference. Individual hit ranges account for all maximum-TP matchings. Structural categories describe nearby scores and selected times,not causal attribution. No new frame inspection,relabelling,inference or independent generalization claim.

| Policy | Candidate stage | Reachable GT | GT-assisted subset F1 ceiling |
|---|---|---:|---:|
| main | all_anchors | 404/419 | 98.177% |
| main | positive_utility | 237/419 | 72.256% |
| main | selected | 214/419 | 67.615% |
| p | all_anchors | 404/419 | 98.177% |
| p | positive_utility | 225/419 | 69.876% |
| p | selected | 199/419 | 64.401% |
| s | all_anchors | 404/419 | 98.177% |
| s | positive_utility | 229/419 | 70.679% |
| s | selected | 202/419 | 65.056% |
| r | all_anchors | 404/419 | 98.177% |
| r | positive_utility | 226/419 | 70.078% |
| r | selected | 202/419 | 65.056% |

Structural per-reference counts:

{
  "main": {
    "selected_neighbor_certain_hit": 207,
    "all_nearby_scores_at_or_below_floor": 168,
    "selected_neighbor_matching_ambiguous": 14,
    "positive_candidate_without_selected_neighbor": 16,
    "no_anchor": 14
  },
  "p": {
    "selected_neighbor_certain_hit": 189,
    "all_nearby_scores_at_or_below_floor": 180,
    "selected_neighbor_matching_ambiguous": 20,
    "positive_candidate_without_selected_neighbor": 16,
    "no_anchor": 14
  },
  "s": {
    "selected_neighbor_certain_hit": 192,
    "all_nearby_scores_at_or_below_floor": 176,
    "selected_neighbor_matching_ambiguous": 20,
    "positive_candidate_without_selected_neighbor": 17,
    "no_anchor": 14
  },
  "r": {
    "selected_neighbor_certain_hit": 193,
    "all_nearby_scores_at_or_below_floor": 179,
    "selected_neighbor_matching_ambiguous": 18,
    "positive_candidate_without_selected_neighbor": 15,
    "no_anchor": 14
  }
}
