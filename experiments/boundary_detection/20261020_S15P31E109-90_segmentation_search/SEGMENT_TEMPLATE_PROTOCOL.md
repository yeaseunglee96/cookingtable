# Whole-interval template energy:preparation before detector metrics

W54 fixed score-pattern matching did not improve F1. W47 locally warped17-lag
profiles around each candidate;W48 changed per-reference boundary aggregations.
Earlier whole-video DTW transferred boundary votes. This hypothesis instead gives
every candidate-to-candidate interval a cost for its whole feature trajectory and
decodes a globally consistent partition. It can use a low-scoring boundary when
that cut improves the surrounding intervals. Human GT density is never rewritten.

Use only the approved,published full-frame letterbox DINO cache attempt2 at2fps,
same frozen weights and original32videos. No new decoding,encoder forward,model
training,trainable head or paid call. Existing cache usage remains attributed to
its original extraction;this preparation's0forwards does not erase that history.

Each cached mean-patch vector represents the half-open cell from its nominal sample
time to the next sample,last cell ending at video duration. This is a numerical
piecewise-constant approximation,not a new image observation or exact decoder PTS.
Subtract the whole-video time-weighted mean and divide by the square root of the
time-weighted mean squared vector norm;use scale1 if variance<=1e-12. No reference
labels enter query normalization. Do not center each proposed interval separately.

For each original GT segment in outer-training videos,compute the duration-weighted
mean normalized vector and retain its original duration. Build no held-out-fold
template bank. Query reference pools also exclude its entire source group. No
semantic label merging or class rebalancing is introduced. Very short segments
can share sampled-frame content;report that sampling limit instead of inventing
additional events. Training-fold template/feature reuse and repeated development
exposure remain explicit limitations for any later selected metric.

Observed input precision:5last segment ends exceed media duration by.125-.367ms
because labels store rounded milliseconds. Retain every original GT value and
original template duration. For feature integration only,intersect template spans
with the observed media interval and divide by that observed span length. Permit
at most1ms rounding discrepancy,otherwise fail instead of silently truncating.
Report clipped observation spans/counts. Never extrapolate images past video end.

For interval[a,b),duration d,feature integral S and squared-norm integral Q,the
template cost is Q-2*c.S+d*||c||^2 + alpha*d*log(d/D)^2,minimized over training
segment templates(c,D),then divided by60(feature-energy minutes). Fixed alpha0
compares content alone;alpha.25/1 additionally compares duration. These weights are
preparation cases,not tuned detector results. The label-free control uses
Q-||S||^2/d,the analytically minimized within-query squared error. Prefix moments
support fractional candidate times without creating image observations.

Edges are0,the unchanged genuine candidate anchors,and video duration. Global
path maximizes sum of(base boundary score-floor) over interior cuts minus fixed
weight times the interval energy. Interior utility need not be positive. Apply
minimum spacing only between interior cuts;video endpoints do not exclude early
or late human boundaries. Optional per-video cut cap is a maximum,never GT count.
Empty predictions remain allowed. Equal objectives prefer fewer cuts,then earlier
lexicographic edge indices. Weight0 checked against the old decoder's optimum;
original control policies will retain their original decoder/tie behavior.

Preparation gates:independent direct fractional-frame moments and interval costs,
all-path exhaustive tiny-DAG tests with cap/spacing,zero-variance inputs and a case
where a negative-utility cut is necessary. Replay all source hashes,32normalizers,
96training-only banks and128reference pools. Pilot one fixed held-out query per
fold on all its candidate intervals;independently sample direct subtraction and
duration costs,and validate zero-energy control objectives and original64outputs.
Record actual source commit,commands,duration,usage and failures. No detector F1
evaluation or new run count until a later grid is frozen and executed.
