# Label-free classical motion-boundary feature preparation

W57 did not improve F1 and its selected-output unions cannot support85%even with
perfect GT-assisted filtering. Published scene review shows meaningful internal
mixing/withdrawal cuts,quiet extras,and unresolved short egg/sauce/serving events.
The hypothesis here is that local motion direction and spatial motion gradients
may distinguish interactions missed by signed DINO appearance differences. It is
not a causal conclusion or a detector performance claim.

Use the same32original videos and a media-only manifest. No label text,timestamps,
counts,new trained model/encoder/head,neural flow,or paid API enters extraction.
Decode gray frames with FFmpeg fps=4:start_time=0 and area resize to width256;
height is max(8,round(original_height/original_width*256/4)*4). This resolution
change from historical width160is explicit;it is not an identical flow control.
Keep the historical4fps frame counts and nominal index/4timestamps exactly.
Do not identify nominal frame targets as exact decoder PTS or robot timestamps.

Consecutive frames use fixed OpenCV Farneback(.5,3,15,3,5,1.2,0),with first-frame
flow zero. Subtract the per-frame spatial median horizontal/vertical flow vector.
Estimated flow and frame-relative cells are not measured hand/object motion.
Camera translation removal can also remove genuine globally uniform motion.

In a fixed4x4grid,accumulate directed full-circle8orientation bins,with cyclic
linear interpolation between adjacent bins. Divide each cell histogram by cell
pixel area;do not normalize every frame/cell to unit length or amplify quiet noise.
HOF uses residual motion vectors multiplied by4to pixels/s,weighted by a strict
residual displacement>0.25pixel/frame mask. Append active-pixel fraction as a ninth
channel. This is a fixed image-space threshold,not a calibrated physical velocity.

MBHx and MBHy respectively use spatial gradients of residual horizontal/vertical
flow. Gradients are3x3Sobel,scale1/8,border REFLECT_101;each gradient vector is
multiplied by4before the same8-bin magnitude-weighted histogram. Do not apply the
HOF active mask to MBH. Each cell contains9HOF+8MBHx+8MBHy=25channels;native cache
shape is N x16x25float32. Derived positioned HOF/MBH/joint views have144/256/400
dimensions. No view is an action probability or verified semantic class.

Before native extraction,commit source/protocol and run the math tests. Separately
implement explicit reflected finite differences,sorted component medians,and
per-cell triangular orientation integration. Compare all400descriptor coordinates
on every actual flow frame before serialization,absolute float64 tolerance1e-9;
record maximum float32 serialization error and require<=1e-4. Preserve failures.

Save fixed label-blind sample indices1,middle,last per video,previous/current gray
frames and computed flow. A separate process should independently decode those
nominal samples from each original video,recompute Farneback and all descriptors,
check cache hashes/frame counts/all finite nonnegative values/view layout and
source/media immutability. No cache is a proof that estimated flow is physically
correct. Local NPZ caches are regenerable;code,metadata,actual logs and checks go
to Git. Limit extraction to two video workers and one OpenCV thread per worker.

This preparation has no detector grid,F1,GT exemplars or choice of boundary counts.
Subsequent temporal descriptors/nonparametric reference banks/decoders require a
separate frozen protocol,outer-fold/source-group exclusion,original human density,
independent matching and actual scene review. Primary1sF185%remains unmet;the
prior observed F1point high53.6408%and separate-policy IoU60.3761%are unchanged.
