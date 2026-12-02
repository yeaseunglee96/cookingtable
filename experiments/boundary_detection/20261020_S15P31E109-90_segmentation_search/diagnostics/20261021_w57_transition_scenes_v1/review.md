# Actual sampled-frame review of certain gain/loss

Two cases selected before viewing by first video ID/reference index within each category. Posthoc descriptive review of W57/s against W56/r,not a new benchmark or human GT review. Seven nominal OpenCV seek targets per original video,not verified decoder PTS or full playback.

## certain_recovery ? 03c4a9ca683f / 120.0s

At nominal118-119s a hand holds a container above the greens;at119.5s the container moves away,at120s the arm is withdrawing,120.5-121s the greens remain in the pan,and a spatula is visible at122s. The sampled frames show a transition from handling a container to a quiet pan and then utensil activity. They do not establish the exact seasoning contents or exact onset of stirring. W57/s predicts120s;priorW56/r has no prediction within1s. A useful phase boundary can align with withdrawal/transition even when sustained stirring is only visible later.

## certain_loss ? 07562391322b / 41.0s

At nominal39-40s a hand is visible above the onion pan;40.5s shows the hand withdrawing near the edge,and41-43s show the onions resting with no visible hand. The human Cooking onions phase begins at41s;priorW56/r predicts40.5s,W57/s has no prediction within1s. This is consistent with a transition from an active hand action to a cooking/waiting phase. The sampled frames do not establish heat status,precise hand motion,or an exact physical onset. A change into low motion can be meaningful;constant pan appearance does not invalidate the human split.

The scenes motivate checking both active-to-quiet and quiet-to-active phases in motion features. They do not prove motion features recover these cuts;W58 results remain pending. Human times,density and labels are unchanged.
