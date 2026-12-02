# W54 fixed score-case boundary matching

Freeze before detector metrics. This is a further development round on the same
32videos/22source groups/451human segments/419boundaries;it is not independent
confirmation after repeated development exposure. Ground truth density remains
unchanged. Primary target:+/-1s one-to-one micro boundary F1 at least85%.

Use the published score-case preparation and its unchanged source hashes.
Four descriptors(point/context x raw/median-centered) and two case aggregations
(pooled3nearest or3nearest source-group minima) yield8conditions. All cases exclude
the entire query outer fold and its source group. Every first-stage score channel
uses that same outer fold. Training-case feature reuse caveat from the preparation
protocol applies;training ranking is not independently nested validation.

Each condition uses pure case ratio or weights.25/.5/.75 mixed with either frozen
F1 or IoU control:7choices. Floors.35/.45/.50/.55,spacing.5/1/2seconds and cap none
or6per minute give24selectors. Total8x7x24+48regridded controls+2original controls
=1394configs. All128outer-fold/query pairs:178432query-config evaluations and
44608held-out rows. No query GT counts,oracle union pruning or routing labels enter
case scores or candidate selection. Cases use real anchors;no new timestamps.

Select maximum training micro F1 and separately training macro-video GT-matched
interval IoU in each original outer fold,ties by config ID. Evaluate the unchanged
held-out fold. Retain8case-condition and regridded-control restrictions under both
objectives:576conditional rows plus64main selected rows. These are correlated
restrictions of one run,not independent experiments. Same-policy interval IoU,
symmetric IoU,precision,recall,density/frequency strata and fixed3second diagnostic
remain required;never substitute another policy's IoU for F1-selected behavior.

Numeric checks:all cached1024case arrays;independently recompute every held-out
array with broadcast subtraction/group minima,training arrays sampled directly;
all44608prediction constraints,selected640graph boundary/scalar metric rows,
independent selected unique utility DAG optima,64old control arrays/metrics,
training rank/tie consistency and independent interval matching. Do not call the
run published/complete before these and actual original-frame review pass.

Review main policy and two fixed conditional F1 policies(context_center/group_min
and point_raw/pooled) using the existing8-case frame protocol. If another observed
conditional result motivates an extra review,label that choice posthoc. Preserve
failures,partial outputs,actual source commit,commands,usage,duration and receipts.
CPU2threads;new encoder inference/training,new heads and paid API calls zero.
