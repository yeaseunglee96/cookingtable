# Actual sampled tolerance-selection scene review

Two posthoc contexts fixed by largest/smallest per-video main-policy3sF1 change,then first nominal changed reference. Seven nominal OpenCV seek targets per case. HumanGTreview,full playback and exact decoder PTS are not claimed.

## largest_decline

GT29s:Add eggs and scramble. At27s the wok is mostly unobstructed;around28/28.5s a hand and utensil approach,and29s shows a hand over the pan. A small yellow egg/yolk is visible by29.5/30s,with the hand/utensil returning around31s. This supports a short egg-addition sequence near the retained human boundary;exact crack/contact and scrambling onset are not established by seven frames. The1s-trained policy predicts28s;the3s-trained policy has no cut within3s. The target?s maximum-matching bounds change1-1 to0-0 at3s,so this is a certain3s assignment loss despite the cohort-level3s improvement. KeepGT29s unchanged.

## largest_gain

GT36s:Cooking onions. At34s the pan contains oil without the later onion pile. By35/35.5s pale curved slices have been added;36-38s show them resting in the pan. The human36s cooking-phase boundary after addition is meaningful even without a fresh stirring motion. The1s-trained policy has34.5s nearby,and the3s-trained policy has34.875/37.5s. At3s the old target-hit range is0-1 and the new range1-1,so the nominal gain is not a certain new recovery:the old maximum matching could already hit this reference. Neither new nearby cut is within1s of36s;do not count this relaxed-tolerance example as primary1s recovery or move the human boundary.

These examples show opposite local effects of selecting on a different tolerance. Global aggregate improvement does not mean every phase is recovered,and reference-wise ambiguity must be retained. Original human density/times and primary1s85%target remain unchanged.
