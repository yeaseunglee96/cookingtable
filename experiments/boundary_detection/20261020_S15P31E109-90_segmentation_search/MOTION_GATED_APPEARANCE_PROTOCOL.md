# Prospective fixed motion-gated appearance features

Freeze before W58 metrics. Require full published original32-video classical
motion and published fixed projected DINO caches,with all metadata/cache/media
hashes unchanged. Historical encoder usage remains linked;new encoder/head/API0.
Only media identifiers and hashes enter this preparation,no labels or GT counts.

At each native4fps time,use the explicit cached2fps most recent appearance hold,
including the documented final-sample reuse. Check actual saved time grids.
Read the existing signed positioned512vector,which already divides16tiles by4.
Use original motion-cell active fraction (residual displacement>.25pixels/frame)
and the independently validated letterbox intersection-area mapping.

Active view512:each signed tile coordinate times its mapped activity. Quiet
view512:times its content fraction minus activity. Content view512:times content
fraction only,a matched geometric control. Paired view1024:active then quiet,
without another normalization. No per-frame unit norm,total-activity division,
timestamp movement,label merging or output-count quotas. Source DINO receptive
fields/padding remain mixed;these gates are not verified hands or object masks.

Check all90941440output coordinates against independent subpixel-raster geometry,
explicit activity reduction and the cached positioned coordinates in float64,
then require float32serialization error<=1e-6. Emit35524native frames and32NPZ
caches. Source math/media must remain immutable through execution. Caches are
local/regenerable;protocol,receipts,actual logs and verification stay in Git.

This producer establishes derivation only. Separate-process saved-output replay,
full publication and independently validated temporal/bank adapters are required
before detector use. No new detector grid or achieved85%claim. W58sources and its
running chain remain untouched. All target human density and times are preserved.
