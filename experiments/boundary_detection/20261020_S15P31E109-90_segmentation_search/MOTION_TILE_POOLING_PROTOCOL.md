# Fixed activity-weighted DINO tile cache preparation

Question for the next benchmark: can content pooling of existing DINO spatial tiles reduce reliance on background position? W33 relative-descriptor experiment remains running and frozen. This preparation does not change its inputs,code or dependencies and does not claim a segmentation score.

Use only all32 SHA-verified local caches from20261020_dino_spatial_tiles_2fps_v1:16 normalized768-dimensional tile vectors per2fps frame. Same pinned DINO weights,no new model/encoder forward,download,training,head or paid call. Input files stay unchanged. No labels,query GT count,other videos or author/style metadata enter the numerical transform. Full-video statistics are allowed for offline segmentation;do not claim causal online operation.

Renormalize each tile in float64. Prepare three768-dimensional per-frame vectors:

1. Uniform:mean of16 tiles,then unit normalize. This is not exactly the original global patch-token mean because serialized tiles were independently normalized.
2. Video variance:weight each tile by its mean squared deviation from that same video's temporal tile mean;normalize16 weights to sum1,weighted pool,unit normalize. These are deterministic unlabeled input-dependent weights,not learned parameters.
3. Motion:weight tile j at frame t by squared distance between tile(t+2,j) and tile(t-2,j),clamping indices to video edges. At2fps this uses+/-1s context. Normalize weights,weighted pool,unit normalize.

When a weight total is<=1e-10,use uniform16-tile weights and count each fallback. Unit-output denominator floor1e-12 leaves zero vectors zero rather than fabricating a direction. Record effective tile count1/sum(weight^2),cache SHA,timestamps,frame counts,actual CPU derivation time and output-array hashes. NPZ remains ignored local cache;metadata,failures and validation go to Git. Cache derivation frame counts are not encoder inference counts.

Risks:camera motion may affect all tiles,continuous stirring may still trigger extra cuts,and downweighting static regions may remove genuine waiting/cooking evidence. No improvement is assumed. Independent scalar/formula and norm/time/hash checks must pass before segmentation use. Then compare equal-grid pool restrictions with existing DINO mean and RP256 controls,retain human451 segments/419 boundaries,and separately evaluate+/-1s one-to-one F1,interval IoU,density/exact-string rarity slices and original frames. Freeze a separate benchmark configuration before execution;this cache preparation is not another completed benchmark.

76 unit tests passed after adding static fallback,single moving tile,frame-permutation invariance of video-variance pooling,and per-tile normalization checks. Code and protocol are committed/pushed before cache derivation. W33 active dependencies remain untouched.
