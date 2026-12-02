# W54:fixed score-case matching did not improve boundary F1

The [published run](runs/20261020_wave54_score_cases32/publication_validation.json)
evaluated1394fixed settings on32videos with451human segments/419boundaries.
All original human segmentation density and +/-1second one-to-one matching stay
unchanged. New score patterns combine16W53cues with2frozen control channels;
fixed labelled-case retrieval compares point/context and raw/centered features
with pooled or source-group-balanced nearest cases. No trainable head or encoder
update. Training cases exclude the query's whole outer fold and source group.
Training feature reuse and prior cohort development exposure remain limitations.

| Selected policy | Precision | Recall | F1 +/-1s | Same-policy interval IoU | TP | FP |
|---|---:|---:|---:|---:|---:|---:|
| Main F1 |54.83%|50.12%|52.37%|52.48%|210|173|
| Main interval IoU |32.35%|67.78%|43.79%|59.22%|284|594|
| Point raw/pooled,F1 selection |48.05%|52.98%|50.40%|53.65%|222|240|
| Context centered/group minimum,F1 selection |47.89%|48.69%|48.28%|49.57%|204|222|

The main F1 selection reproduces all32old endpoint arrays. New-case-condition
F1-selected results span46.04-50.40%,below52.37%. See the
[18conditional policies](runs/20261020_wave54_score_cases32/family_conditions/report.md).
Higher recall under IoU selection is accompanied by594false positives;the
same-policy symmetric interval IoU is27.98%. Do not combine its IoU with the
different F1-selected policy. Prior observed separate-policy IoU59.59% is unchanged.
The primary85%F1target is unmet.

## Both meanings of frequency

Point raw/pooled adds12TP but67FP overall. In sparse videos(<2human boundaries/min),
recall remains39/71 but FP rises60to80 and F1 falls45.88to41.05%. Dense videos
(>=4/min) improve recall73to77/160 but FP rises35to46 and F1 stays about54.4%.
Singleton label hits rise56to58/107;frequent-label hits107to117/210. These are
normalized exact-text frequency groups,not a merged semantic taxonomy. Unmatched
predictions have no action class,so frequency-group precision/F1 is not inferred.
Ambiguous one-to-one assignments are reported as bucket hit ranges separately.
[Full density/frequency evidence](runs/20261020_wave54_score_cases32/strata/report.md).

## Original scenes

The24predeclared sheets have17direct case inspections over15distinct image hashes
and7verified exact published-image reuses. These are agent observations,not human
GT review,full playback or exact decoder PTS validation. Quiet cooking transitions
after an egg addition remain missed;the next egg batch at156.5s is visible but
predicted1.5-1.625s early. Other extra boundaries mark real stirring/tossing inside
broad cooking labels. A quiet pan false positive and incidental cloth/handle motion
also occur. Keep these distinctions:human detail is respected,while internal
subactions are not automatically new benchmark targets.

[Direct observations](runs/20261020_wave54_score_cases32/direct_frame_observations.json),
[frame validation](runs/20261020_wave54_score_cases32/standard_frame_review_validation.json).

All4numeric checks and21postprocessing steps passed. Independent subtraction
recomputed all256held-out score arrays/54456candidate values;2304training values
were sampled. All44608predictions satisfy constraints;640selected boundary rows,
602unique utility optima,11152training-rank rows and80choices were checked.
All selected interval assignments were checked independently. A missing review
document caused the first frame-note finalizer attempt to fail before writing
any review document or marker. That failure and the corrected actual execution
are preserved;the detector was not restarted. New frame decoding for QA is
separate from new feature extraction;no new encoder inference/head or paid calls.

Completed summary:54runs/111main/244conditional policy rows. This method is retained
as a verified negative result. Further work must improve discrimination of action
starts/ends and quiet states beyond these fixed score-pattern combinations,with
the same human labels and85%target.
