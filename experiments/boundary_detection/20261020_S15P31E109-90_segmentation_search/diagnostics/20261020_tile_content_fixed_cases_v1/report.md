# Fixed inspected cases:tile-content features

Post-hoc4-case feature inspection,not detector predictions,semantic accuracy or a benchmark. Cases reuse SHA-verified previous agent frame reviews. No new decoding,inference,training or paid calls. Human labels and85% targets unchanged.

Traces show raw1-second left/right windows with a1-second central gap,at the original2fps grid. The vertical marker is a human reference or a previously unmatched prediction from another detector. It is not a cut proposed by this cache. Each method averages16 cosine costs;normalization and68-dimensional motifs are not plotted.

![Raw feature traces](traces.svg)

| Video | Fixed event | Nearest native sample | Same position | Assignment | Nearest |
|---|---:|---:|---:|---:|---:|
| 714664eea0a8 | 108.300s | 108.500s | 0.224419 | 0.224419 | 0.193195 |
| 6cf7b104c50e | 167.000s | 167.000s | 0.129404 | 0.129404 | 0.112952 |
| ca2f567d41c9 | 263.500s | 263.500s | 0.043616 | 0.043616 | 0.043616 |
| ae125f5dd5b3 | 240.000s | 240.000s | 0.060520 | 0.060520 | 0.058488 |

Assignment/nearest costs cannot exceed fixed-position costs before separate channel normalization. Smaller values alone do not establish better boundary discrimination. The four hand-picked development examples cannot estimate generalization or overall error rates.

- [Previously reviewed frame sheet](../../runs/20261020_wave40_label_text_states32/t/images/boundary_f1_low_714664eea0a8.jpg); [review receipt](../../runs/20261020_wave40_label_text_states32/t/agent_review_complete.json).
- [Previously reviewed frame sheet](../../runs/20261020_wave40_label_text_states32/t/images/boundary_f1_high_6cf7b104c50e.jpg); [review receipt](../../runs/20261020_wave40_label_text_states32/t/agent_review_complete.json).
- [Previously reviewed frame sheet](../../runs/20261020_wave39_profile_shapes32/false_positive_review/middle_ca2f567d41c9.jpg); [review receipt](../../runs/20261020_wave39_profile_shapes32/false_positive_review/agent_review_complete.json).
- [Previously reviewed frame sheet](../../runs/20261020_wave40_label_text_states32/t/false_positive_review/dense_ae125f5dd5b3.jpg); [review receipt](../../runs/20261020_wave40_label_text_states32/t/false_positive_review/agent_review_complete.json).