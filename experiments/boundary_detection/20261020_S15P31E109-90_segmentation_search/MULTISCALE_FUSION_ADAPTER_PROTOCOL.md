# W60 cached-score adapter pilot

Require fully published W59 and passed full real fusion preparation before execution. Grid and local import closure must match committed blobs. Preserve all prior outputs;no automatic overwrite or retry.

Replay64original W42selected arrays and64W59main selected arrays at original heldout folds. Then choose the minimum-anchor video by(anchor count,video ID)for each of4outer folds without reading itsGT score. Independently calculate all18fusion forms x4positive/negative choices:288complete candidate arrays,using scalar statistics.fmean,sorted central statistics.median or max. Verify all7pure/fixed-base mixtures per cue:2,016arrays. Use frozen0.5floor and1s spacing for2,016independent utility-optimum checks against a separate optimizer. No query labels/counts select cuts or pilot queries;no detector P/R/F1/IoU computed.

The pilot does not independently recompute source feature distances;that evidence is inherited with its exact W59 scope. It does not validate all operating points,training-rank selection or heldout detector performance. Those remain required after the full10,604-setting search,alongside exact replay of every old configuration?s heldout outputs and saved old training ranks. Keep every original human label/time/density,paid/new encoder/head calls0,and primary1s one-to-oneF1 >=85% unchanged.
