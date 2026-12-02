# W59 saved-result review protocol

Declared before observing W59 detector metrics. Main outer-training selection plus p=paired_contrast/augmented/proposals and s=paired_profile/augmented/proposals are the standard inspection policies. No GT timing, count, density or tolerance changes.

After all four independent numeric checks pass, run 27 analysis steps: fixed 1s/3s evaluation without reselection; 33-condition consistency report; two saved-condition exports; interval matching on exports; all-policy density/frequency assignment diagnostics; then analysis, viewer, DOM verification, false-positive extraction and three previous-policy comparisons for each main/p/s policy.

Expected fixed-tolerance rows:4480, exact original 1s rows:2240, summary rows:140. Expected strata:2240 selected metrics,6720 frequency-video rows,210 density rows and210 frequency summaries. Frequency uses exact normalized human strings and reports recall with maximum-matching assignment bounds, not class F1.

Inventory 24 standard original-frame sheets against published W57 hashes. New sheets require actual agent inspection and recorded observations; identical reused sheets require published image/marker/review evidence. Human review, full video playback and exact decoder PTS validation are not claimed. Optional r export is explicitly posthoc and only for an observed conditional F1 high outside p/s, requiring eight further actual inspections.

No automatic completion or publication claim follows from numerical checks or image creation. Primary target remains +/-1s one-to-one micro boundary F1 >=85%, with original human density respected; same-cohort repeated development exposure remains a limitation. Paid API calls:0.
