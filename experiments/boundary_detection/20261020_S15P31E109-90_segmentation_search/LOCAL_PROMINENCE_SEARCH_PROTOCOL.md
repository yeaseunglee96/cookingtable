# W61 matched-budget local score calibration experiment

Freeze before W61 detector metrics. W60 is fully published;its observed conditional
F153.8562%does not exceed W58/r54.2714%. W59 fixed selected-score support ceilings
are below85%,motivating a score change rather than spacing-only retuning. Preserve
the original32videos/22groups,451human segments/419boundaries and4outer folds.
Primary +/-1s one-to-one microF185% remains unmet;3s is a separate endpoint.

Use all18pure W60fusion cues and4positive/background bank choices. Compare raw,
the exact existing W36local10 rank transform(radius5s),and amplitude-aware
time-weighted prominence at radii2/5/10s with minimum scale0.025. Original source
exclusions and saved score identities remain unchanged. No new encoder,trainable
head or paid call. The prominence kernel's score-hold/time integration is a
numerical function,not additional observed frames or exact decoder PTS validation.
Centered score context reaches10seconds,so no online robot latency claim.

Each method gets identical1944settings:72cues x3blends x3floors x3spacings.
Blends are pure cue,or50:50with either original-fold-selected W60automatic F1/IoU
score. Floors0.35/0.5/0.65;spacings0.5/1/2s;no cut cap. No query GT density/count
or action labels enter inference. Add2exact W60selected controls and18score-only
regrids,total9740settings. Only these64old selected timestamp/metric rows are
replayed;do not claim full339328old-grid replay. Raw controls use the same new
blend sources/search budget as calibrated methods,not the original W60grid.

Original outer-training queries choose maximum microF1 and separately macro-video
GT-matched interval IoU,tie by config ID. Report main and6restricted conditions
(raw/rank5/prominence2/5/10/regrid)under both objectives. Expected311680heldout
and1246720outer-query outputs;64main+384restricted selected rows;77920training
rank rows,56choices,14summaries. Save all36864derived score arrays in9216records;
raw9216W60arrays are bound separately,not recomputed as new evidence. Repeated
development exposure and training-case reuse do not become final confirmation.

Before actual search require committed grid and full source closure,passed
synthetic/real prominence arithmetic preparation,and a W60actual adapter:
64selected controls exact;4minimum-anchor actual-heldout queries x72cues x5methods
=1440full score arrays independently checked. Three fixed blends each give4320
mixture arrays and4320independent utility optima at floor0.5/spacing1s. Rank control
uses independent scalar4fps interpolation/tie counting;prominence uses separate
scalar interval integration. Pilot is arithmetic/control validation,not accuracy.

Postrun independent checks must cover derived arrays,all output constraints,
selected boundary/interval matching and utility optima,training selection/ties,
original controls,1s/3s,density/exact-string frequency and actual sampled scenes.
Predeclare main,prominence5 andrank5 reviews(24contexts);any later point-high
inspection is explicitly posthoc. Preserve failures and exact original process
identities;never restart because an observation timed out. Publish verified units
to Git;do not count the detector complete before numeric and scene gates pass.
