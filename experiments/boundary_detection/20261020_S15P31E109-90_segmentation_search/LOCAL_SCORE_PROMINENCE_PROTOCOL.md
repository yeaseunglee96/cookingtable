# Local score prominence: mathematical preparation before detector search

W59 published support audit shows that its selected positive-score pools cannot
support the primary +/-1s F1 target even after perfect GT-assisted pruning. W60
multiscale fusion's provisional results do not exceed W58. Its independent checks
and actual scene review are still pending. Neither result is redefined as success.

W36 already tested whole-video and local10/local30 time-percentile ranks. This
hypothesis is specifically amplitude-aware local centering with a fixed minimum
scale, applied later to independently verified cached cues. It is not a claim
that local query calibration or temporal contrast is new to this workspace.

Input is strictly increasing genuine anchor times and finite scores in[0,1]. Hold
score i from anchor i to the next anchor, extending the first/last values to the
video endpoints. This is a numerical score function, not new decoded frames.
For each anchor integrate that function over its clipped +/-R-second window.
Compute the lower time-weighted median m and time-weighted mean absolute deviation
a around m. Return .5+.5*(score-m)/(abs(score-m)+max(a,.025)). Use a relative
32-float64-epsilon mass band for median half-mass ties. Constant scores map exactly
to.5. The scale floor prevents arbitrarily tiny fluctuations being amplified to
full confidence. Candidate density must not replace elapsed-time weights.

Prospective radii2/5/10seconds are mathematical preparation cases,not selected
performance parameters. This centered transform can use up to10seconds of future
score context;no online causal-controller or robot serving latency is claimed.
The function consumes no query GT,label frequency,density,boundary count or action
text. No new encoder,trainable head or paid API. Human labels remain unchanged.

Before any actual-data benchmark,compare complete arrays with an independent
scalar interval-overlap/weighted-quantile calculation;test constant and tiny-noise
signals,uneven anchors,endpoint clipping and redundant same-value cell splitting.
Commit source before executing the mathematical probe. Preserve failures without
overwriting prior outputs. Later actual saved-array validation,decoder integration,
train-only parameter selection,original controls and scene reviews remain required.
This preparation is not a completed detector experiment or an accuracy result.
