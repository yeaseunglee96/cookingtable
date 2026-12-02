# Actual saved-score local prominence pilot

Numerical preparation only;no detector selection,P/R/F1 or accuracy improvement. The fully published W59scores and unchanged W36anchors are reused. No video decode,new encoder/head/API orquery GT use.

Four actual heldout queries were chosen by minimum candidate count in their original fold,tie by video ID:

| Fold | Query | Anchors |
|---|---|---:|
| 0 | 03c4a9ca683f | 147 |
| 1 | 714664eea0a8 | 102 |
| 2 | e423d5a17307 | 193 |
| 3 | dccab305e722 | 101 |

All384saved input arrays,at three fixed radii,produce1152score arrays plus baselines/deviations(3456arrays total). Independently checked156384score coordinates and469152total output coordinates;maximum scalar error2.220e-16. Full arrays in these four panels were checked,not all128outer-query panels.

Synthetic prerequisites include constant signals,tiny-noise amplitude bounds,uneven time grids,endpoint clipping,additive score offsets,redundant same-value cell splitting,and10invalid-input rejections. W36already tried local percentiles;this prototype uses elapsed-time weighted medians and mean absolute deviation with fixed0.025scale floor. It uses up to10seconds of future score context and makes no online-controller latency claim.

A future actual benchmark still needs frozen training-only parameter selection,inherited controls,complete heldout outputs,independent matching/selection checks and actual scene review. Primary1sF185%remains unmet. See the bound source/protocol and closed caller receipt.
