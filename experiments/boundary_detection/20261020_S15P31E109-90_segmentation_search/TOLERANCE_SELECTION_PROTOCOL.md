# Independent training-fold selection for one and three seconds

The existing fixed-tolerance diagnostics rescore1s-selected predictions at3s;
they do not train-select a3s policy. This supplement uses only fully published
W57score curves and its unchanged2288configurations,original32videos/22groups,
451segments/419boundaries and four source-group folds. No new cue,encoder,head,
API,GT timestamp,density adjustment or inference access to query GT/counts.

For each outer fold,replay each configuration on every query using that outer
fold's already verified source-group-excluded score curves. Evaluate at1s and3s
with maximum one-to-one cardinality. Select separately at each tolerance using
microF1 on queries outside the outer fold,tie-breaking by existing configuration
ID. Main selection covers the full grid;13restricted family selections remain
separate descriptive conditions. Training feature/label reuse and repeated
development exposure are limitations,not independent final confirmation.

Require exact reproduction of original1s selection IDs and all448main/family
selected1s timestamp arrays;all73216heldout1s count rows must match original W57.
Store every outer-query/configuration count row and deduplicated cutsets,all
training rankings and selected IDs. Evaluate each selected policy at both1s/3s
to expose the tradeoff. Keep±1s F185%as the primary goal;3s cannot replace it.

Expected292864outer-query/configuration rows,18304training ranking rows,
112selected choices,and1792selected evaluation rows (14policy scopes,two
selection tolerances,two evaluation tolerances,32videos). New arrays use only
the archived candidate locations and unchanged decoder. Full numeric replay,
source-group exclusion checks and actual sampled original-scene review remain
required before these selections are treated as a completed evaluation. This
supplement does not increment the count of newly extracted feature experiments.
