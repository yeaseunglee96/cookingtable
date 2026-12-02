# W59 published-score support diagnostic

Analyze only fully published W59 main/p/s F1-selected policies and explicitly posthoc r. Replay selected cuts exactly using independently checked saved gated scores and inherited controls. No feature regeneration,detector search,GT relabeling or inference changes.

At +/-1s compare all candidates,the policy-specific positive-utility pool,and selected cuts. Cross-check maximum-cardinality TP using ordered-greedy and independent graph matching. The GT-assisted perfect subset bound2TP/(TP+419) discards spacing/caps and FP. It is an optimistic feasibility diagnostic,not a detector result. At least310matchable references are needed for85% even with zeroFP. A low positive-score ceiling applies only to that frozen score/floor;new evidence or thresholds may differ.

Record per-reference anchors,positive scores,selected times and minimum/maximum hit over all maximum-TP matchings.4policies x419=1676reference records;4x32x3=384support rows. Human labels/density unchanged,r remains posthoc. Freeze sources/dependencies before actual execution;preserve failures and do not overwrite output. No new frame interpretation,new encoder/head/API call or generalization claim.
