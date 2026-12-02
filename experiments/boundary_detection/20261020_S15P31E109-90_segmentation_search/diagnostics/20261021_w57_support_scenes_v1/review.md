# Original-frame support bottleneck review

Two posthoc examples selected by fixed video ID/reference-index order before viewing. Seven nominal OpenCV seek targets each. Actual agent image inspection completed;not human GT review,full playback or exact decoder PTS validation. No label changes and no new detector result.

## all_nearby_scores_at_or_below_floor.jpg

GT12s: sampled frames show the wok resting on the burner at10/11/11.5s,a hand at its handle around12s,the wok lifted and tilted at12.5s,and its side/base visibly raised at13/14s. This supports a visible pan-motion transition near the retained human boundary;it does not identify exact action onset or justify moving GT. The actual selected main configuration in this video is inherited regrid_joint75,not a new temporal cue. All four anchors within1s score below0.5;maximum0.4916757683. No prediction lies within1s. Thus this example documents inherited-score support failure,not causal failure of every W57 feature.

## positive_candidate_without_selected_neighbor.jpg

GT195s: at193s a hand releases pale thin strips over the pan;at194/194.5s they lie piled on the food. A utensil approaches from the right around195s and visibly mixes/moves the pile in195.5/196/197s. Exact ingredient identity and exact start time are not established by these seven frames. Saved main scores have positive candidates194/194.25/194.5s,while selected193.25s is1.75s beforeGT and outside1s. The2s minimum spacing makes193.25 incompatible with those three nearby positive candidates. This is consistent with a stronger earlier preparation peak displacing support for the later labelled cooking phase;it is not proof that lowering spacing alone improves overall F1. Keep the humanGT195s unchanged.

The two failure modes coexist: a meaningful visible transition can receive no positive utility,while another transition can lose to a nearby earlier peak. Neither example establishes a general feature effect. Fixed multiscale fusion still needs independent real-array checks and the complete heldout detector benchmark.
