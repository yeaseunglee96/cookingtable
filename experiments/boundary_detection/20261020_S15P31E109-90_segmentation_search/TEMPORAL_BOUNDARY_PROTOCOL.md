# Exact-time temporal boundary reference preparation

Use the fully published signed temporal-bin preparation and its approved projected
DINO parents. W56 is complete at main1sF153.5802%,conditional observed53.6408%;85%
remains unmet. No new detector metrics are computed during this input preparation.

Keep original32videos/22groups/451segments/419boundaries,original four outer folds
and W36 archived candidate anchors. For every outer fold,construct banks only on
videos outside that fold. For every query,exclude its source group from the entire
reference pool. Query-fold GT times,count,density and labels never create features
or choose inference settings. Checking hashes of the evaluation inputs is separate.

One positive event is one exact original human boundary. Also prepare fixed feature
samples at offsets[-0.5,0,+0.5]seconds,discarding out-of-support augmented samples
without clipping/moving the original boundary. Each event retains its exact center.
For augmented distances,minimize over its samples,then count the canonical event
once when finding nearest events. This prevents one jittered event supplying three
neighbor votes. Exact-event and augmented-event scoring remain separately identifiable.

Uniform negative centers are1,3,5,...seconds strictly before video duration,more than
2seconds(+1e-9 numerical guard)from every training boundary. Proposal negatives use
the same exclusion on that outer fold's saved anchors. If a video's proposal bank
is empty,use its uniform bank and record the fallback;fully empty negative banks
remain empty and must not be silently relabeled. No semantic classes are merged or
balanced. Original human frequency/density is retained,not increased by augmentation.

Evaluate all3views x3half-widths(1/2/4s)using the published float64 integral kernel
on the parent cached float32vectors. Native preparation was serialized float32;
arbitrary-time inference features use float64 directly and require their own audit.
Use exact candidate anchors and reference times,not interpolation of native scores.
Offline symmetric4slookahead remains explicit;this is not a causal controller.

Before a detector grid,independently reconstruct all96bank memberships and128query
reference pools,all1152candidate-descriptor tables and864training-bank descriptor
tables with sparse overlap weights and independently normalized raw parent vectors.
Compare all coordinates at2e-10absolute tolerance. Re-read archived anchors independently.
Audit distinct-event distances against direct SciPy cdist and scalar toy/exhaustive
checks. Record all hashes,counts,failures and actual logs. No learned encoder/head,
new frame decoding or paid API. Training-reference label reuse and repeated cohort
development exposure remain limitations;this is not a new independent test split.
