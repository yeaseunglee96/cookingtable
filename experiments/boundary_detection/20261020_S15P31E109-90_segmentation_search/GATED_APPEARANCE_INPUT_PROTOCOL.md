# Prospective gated-appearance exact-time event inputs

Freeze before W58metrics. Require full32-video gated-appearance publication and
separate90941440coordinate replay;never use incomplete feature directories.
Keep all original source-group folds,candidate positions,GT times and density.

Four raw views active512,quiet512,paired1024,content512 each share one unlabeled
time-weighted center/scalarRMS normalizer per video:128raw normalizers,not256.
Offer profile and locally centered contrast forms,three equal bins over[t-w,t+w]
with w=0.5/1/2seconds. Reuse the separately checked exact-integral kernel and
constant extension outside0..duration. Eight forms/24feature profiles;dimensions
1536for active/quiet/content and3072for paired. Offline lookahead is at most2s;
native4fps nominal targets still hold2fps appearance,not new visual resolution.

Only outer-training GT creates canonical event banks with exact and0.5s-jitter
alternatives. Preserve the original uniform/proposal negative rules,96training
banks/128reference pools,and strict query-group/outer-fold exclusion,including
training-selection queries. No class-frequency or GT-density quota enters inference.
Content is the matched geometric control;gated signals are approximate image
activity,not hand/object labels. Padding,receptive fields and training-case reuse
remain limitations.

First verify a deterministic synthetic cache through the new loader/four shared
normalizers and all24descriptors against independent sparse overlaps,including
off-grid centers,partial final cells and boundary extension. This math-only check
does not use real derived caches or authorize detector use. After actual feature
publication,a full audit must rebuild all96banks/128pools/128normalizers,all
3072query+2304training descriptor tables,and384direct-distance panels before a
detector grid. No full audit or detector benchmark is claimed by this preparation.
