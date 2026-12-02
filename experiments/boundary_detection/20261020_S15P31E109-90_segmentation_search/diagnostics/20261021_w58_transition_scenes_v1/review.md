# W58 versus prior F1 high:matching-label recovery/loss scenes

First video ID/reference index per certain gain/loss in W58/r versus W56/r,fixed before viewing. These two cases happen to share the exact human label and frequency2. They illustrate differing saved-policy outcomes,not a semantic-label error or an estimated frequency effect. The broader diagnostic has13certain gains,19certain losses,20assignment-ambiguous references;gains minus losses need not equal the aggregateTP delta-5. W58/r improvesF1 by loweringFP23whileTP decreases5.

## certain_recovery

Recovered GT84.5s:82.5-84s show a utensil at a wok with existing cooked ingredients. A bowl of brown diced contents enters around84.5s and is held by the pan85-86.5s,with a spoon/ladle moving over it. This supports an ingredient-addition preparation sequence near the retained human boundary;the exact contents or first transfer into the wok are not established by the seven frames. W58/r prediction84.5s is a certain hit over every maximum-TP matching;W56/r has no hit over any such matching. No human reference was shifted.

## certain_loss

Lost GT51s:49-50.5s show a utensil moving food in the wok. A bowl/container with orange-brown diced contents appears near the lower edge around51s and the utensil/hand moves near it and over the wok51-53s. This is another ingredient-addition preparation context;exact ingredient identity and transfer onset are not established from these samples. W56/r prediction51.625s was a certain1s hit,while W58/r has no possible1s hit in any maximum-TP matching. Retain the originalGT51s and label. Similar action labels and frequency do not guarantee equal saved-score behavior;these two posthoc examples are not causal attribution or a statistical frequency effect.

Seven nominal OpenCV seek targets per image,not full playback,humanGTreview or exact decoder PTS validation. No new detector,GT edits or85%claim.
