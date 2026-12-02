# W56 independent verifier preparation

The original W56 producer remains unchanged. Committed verifier sources reconstruct
all384heldout energy tables, sample48training tables/144pairs, verify all28288
heldout path witnesses, independently optimize selected paths, and check896selected
boundary rows plus7072saved ranks/112choices/28summaries. These are planned full-run
checks; they have not yet passed for the running detector. Remaining1104training
cost tables receive metadata/reference checks, not full independent recomputation.

The actual verifier pilot passed:12complete predeclared tables,63036interval values
and24NetworkX graph optima. Maximum independent cost disagreement1.33e-15;
maximum objective gap2.22e-16. Two independent-kernel tests passed too. This remains
one-video verifier preparation, not a new detector score or all-heldout validation.

First attempt failed the bit-exact original-table hash check. The frozen original
used two numerical threads; that probe used one. A separate explicit one/two-thread
comparison found only the global_projected reference_halves a0/a025 table hashes
changed, with maximum numeric difference1.3877787807814457e-17. At two threads all12
original hashes reproduce. Original failure logs/source commit remain preserved;
no detector restart, tolerance relaxation, label or model change occurred.

[Actual first failure](../../pipeline_receipts/20261021_projected_verifier_prep.json),
[actual second execution](../../pipeline_receipts/20261021_projected_verifier_prep_v2.json),
[pilot evidence](receipt.json), [immutable supervisor launch](../../pipeline_receipts/20261021_wave56_projected_paths32_continuation_launch.json).
The supervisor checks the exact original producer and wrapper identities, waits
for successful terminal receipts, then runs the committed independent checks.
It never restarts the detector or claims actual frame review/publication is done.
Paid calls0. Human451segments/419boundaries and the primary1s85%target remain unchanged.
