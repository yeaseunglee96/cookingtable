# Prospective explicit appearance hold

Published projected DINO metadata contains17762frames at2fps. Complete native
motion metadata contains35524frames at4fps. Per-video n_motion minus2*n_DINO
is-1,0or+1. Thus array doubling is not a valid general alignment operation.

On nominal motion index i,time i/4,use the most recent available appearance
index min(floor(i/2),n_DINO-1). Values are held to the next sample,with the final
appearance held through the declared media endpoint. Final nominal target lag
in this cohort is0,0.25or0.5seconds. This records existing sampling conventions;
it is not new optical information at4fps,exact videoPTS or a corrected timestamp.
Motion at nominal t estimates flow from the preceding4fps frame to that frame;
the two features therefore have distinct support even with the same timestamp.

This math probe checks35524indices on grids reconstructed from actual32metadata
counts against an independent integer mapping. It does not check actual saved
time arrays or derive fused features. Full native publication,actual timestamp
checks,unchanged immutable sources and the separately validated spatial mapping
are required before feature derivation. No labels,model/head,API or metrics here.
