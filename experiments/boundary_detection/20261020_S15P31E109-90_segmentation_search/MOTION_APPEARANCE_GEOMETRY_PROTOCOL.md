# Prospective motion-gated appearance geometry

Motivation: actual W57 sampled gain/loss scenes include active-to-quiet phase
changes. W58 motion-only results are still unknown. No detector grid, new features,
performance improvement or whole-cohort derivation is established here.

The published frozen DINO cache pools sixteen square letterbox tiles. Classical
motion pools sixteen equal original-frame cells. Their indices do not align in
portrait or landscape letterboxes. Map motion-cell activity fractions onto DINO
tiles using exact rectangular intersection area divided by full DINO tile area.
Rows are DINO y,x;columns are original motion y,x. Padding contributes zero.
Uniform unit activity yields each tile's content fraction,not unit activity on
every tile. This is a geometric approximation of a piecewise-constant activity
field;it cannot recover subcell motion or remove padding influence from existing
DINO vectors. Aspect rounding and encoder receptive fields remain limitations.

Given signed projected tile appearance and activity in[0,1],multiply each tile
by mapped activity for the active view,and by content fraction minus mapped
activity for the quiet view. Divide by sqrt16 as existing projected tile features.
Their sum equals content-weighted appearance. No division by total activity or
per-frame unit normalization:quiet frames must not amplify tiny motion. This is
a fixed product representation,not hand/object segmentation or a trained head.

Before full feature preparation,independently check all32published geometry
records using a dense subpixel area raster at four samples per pixel on each
axis. Integer geometry and four equal cells make this exact for their boundaries.
Check arbitrary cell activities and signed appearances,zero/unit activity,
content conservation and no-letterbox identity. No labels,GT counts,new encoder
forward,trainable head or paid calls enter these math checks.

Future derivation requires the fully published native motion cache and immutable
DINO publication,explicit2fps/4fps hold conventions and full independent array
verification. No silent temporal interpolation or exact decoderPTS claims.
Human segmentation density and +/-1s one-to-one F1 target85%remain unchanged.
