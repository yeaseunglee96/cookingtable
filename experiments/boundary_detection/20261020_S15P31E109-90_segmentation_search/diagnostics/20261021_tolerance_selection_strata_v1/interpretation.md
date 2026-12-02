# Interpreting frequency and density without changing human detail

On W57main selected at1s and evaluated at1s,the sparse group has71human boundaries and93predictions (131.0%);dense has160boundaries and103predictions (64.4%). Sparse precision39.78%/recall52.11%,dense precision65.05%/recall41.88%. The detector oversplits sparse videos relative to these labels and undersplits dense videos. This does not show that either human density is wrong,nor does it justify passing GT density/counts into inference. New evidence-sensitive cues remain necessary.

Exact-string frequency has no simple increasing recall trend in this observed policy:singleton55/107=51.40%,2-4occurrences44/102=43.14%,at least5occurrences101/210=48.10%. These are boundary-recall groups,not class prediction accuracy. At3s,the2-4group nominal52/102can range46-62hits across maximum matchings (45.10%-60.78%);the ranges are nonadditive across groups. Wider tolerance can increase assignment ambiguity as well as credited hits.

Three-second-selected minus one-second-selected main F1 is-0.4472percentage points at1s,with descriptive group-bootstrap interval[-2.3779,+1.2599]points. At3s it is-0.4357points,interval[-2.2727,+0.9217]. These fixed-selection,development-exposed22-group intervals include0;they do not establish a clear improvement or a reliable population deterioration. They are not independent final confirmation.

Video-macroF1,per-density precision/recall/F1,FP/minute,prediction/reference ratios,frequency recall with matching bounds,and paired uncertainty are retained together. Class precision/F1 cannot be assigned to unlabeled unmatched cuts. The linked source supplement contains actual sampled oil-handling/heating and rice-phase scenes;quiet stages remain meaningful even when image motion is low.

The main four-panel figure was actually inspected. Its CSV-based vector export uses a same-figure PNG preview byte-identical to the inspected original PNG;the SVG XML parses successfully. This is same-figure preview QA,not a claim of an independent browser SVG renderer. SVG is shared;PNG previews are local and regenerable.

Primary1sF185%is not achieved. No new detector,policy selection,model/head/API,human GT revision or independent-final-data claim. These descriptive strata cover the published tolerance supplement only.
