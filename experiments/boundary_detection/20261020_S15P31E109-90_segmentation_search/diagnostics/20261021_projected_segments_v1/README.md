# Projected segment inputs: preparation passed

All three frozen views (positioned512, sorted512, global_projected32) passed
independent cell-overlap checks for96whole-video normalizers,288whole-segment
and288ordered-half training banks, and384reference pools. Original human451
segments/419boundaries, four folds and archived anchors are unchanged.

Across288fixed short beginning/middle/end intervals,1728query/reference energy
checks used independent weighted SciPy squared distances. Maximum absolute
disagreement: 1.2601031329495527e-14. These are sampled interval
energy checks, not exhaustive future decoder-table verification.

Actual run: `a2ed7d6d869fc6f59ed5485be8003c56c1e4bc89`, successful exit0 with immutable
stdout/stderr and source hashes in the linked pipeline receipt. Source cache
provenance and all original labels/media were hash checked again at publication.

No detector grid/predictions/F1 were evaluated. The55completed detector runs and
observed conditional F153.32% remain unchanged; primary1s85% target is unmet.
The next detector search may compare these views with the existing global path
decoder; each new grid still needs its own prelaunch and postrun verification.
No new decoder frames, encoder inference, trainable head, or paid API calls.
Historical encoder usage is retained separately in the publication receipt.

See [fixed protocol](../../PROJECTED_SEGMENT_PROTOCOL.md), [input audit](receipt.json)
and [actual execution](../../pipeline_receipts/20261021_projected_segments_prep.json).
Training reference-label reuse and repeated development exposure remain explicit.
Tile-list permutation invariance is not image invariance or semantic recognition.
