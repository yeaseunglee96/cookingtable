# Signed occupancy motifs: full-cache preflight passed

This checks a new non-trained descriptor, not boundary detection performance.
The observed best +/-1 second boundary F1 remains 52.37%; 85% is unmet.

Execution code: `31abf96f9ec844fded052bf9d68f9ea868eec5fc`.
[Receipt](receipt.json), [384 descriptor checks](descriptor_checks.json),
[reference pools](reference_pools.json), [reference bank indices](reference_banks.json),
[protocol](../../OCCUPANCY_MOTIF_PROTOCOL.md).

- Replayed hashes of all 32 audited occupancy caches (35,524 source frames).
- Independently rebuilt 417,456 complete-context descriptor vectors using direct
  bin slice means rather than producer cumulative sums: maximum error **0.0**.
- Checked both context windows, all three feature views, and signed/unordered
  temporal variants. Invalid edge contexts remain separately masked.
- Verified all 128 fold/query reference pools match the historical cohort's
  reference-video lists and exclude the held-out fold and query source group.
- Independently checked positive and negative indices in 64 reference bank pairs.
- Actual wrapper time 2.7300 seconds; probe body 1.8154 seconds. No new frame decode,
  encoder inference, trainable head, API call, paid call or human labeling.

Five meaningful kernel tests also passed: independent scalar context and distance
calculations; temporal reversal versus unordered control; static offset and tiny
signal behavior; incomplete contexts; and group/fold exclusion. The initial test
used exact float equality for a mathematically invariant reversal; a 5.55e-17
prefix-sum rounding difference led to the declared 1e-12 tolerance instead. The
production transform was unchanged. Its original failed output is preserved.

Earlier actual preflight failures are retained under v1 and v2. The first compared
entire historical pool dictionaries despite additional `query_role` metadata;
the second passed boundary dictionaries instead of their `time_s` values to the
scalar interface. Only those input/comparison adapters changed. No partial detector
results were produced or discarded.

The next required evidence is fold-excluded nearest-example score reconstruction,
a frozen benchmark grid with old-policy controls, independent selected prediction
and metric checks, and original-video failure inspection. Temporal descriptors
passing numerical checks does not show they distinguish actions or improve F1.
