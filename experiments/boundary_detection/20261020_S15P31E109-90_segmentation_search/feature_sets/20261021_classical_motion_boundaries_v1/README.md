# Verified classical motion-boundary features;no detector benchmark

Same32original videos,35524native4fps frames. New area-resized width256is explicit versus historical160. Classical Farneback flow,median translation removal,4x4cells,cyclic8-bin HOF plus active fraction and MBHx/MBHy. Native shapeN x16x25;derived HOF/MBH/joint dimensions144/256/400. No human labels/counts enter extraction;new model/encoder/head and paid API0.

Six committed math tests passed. All14209600descriptor coordinates were independently integrated during actual extraction;maximum float64 error5.96855898038e-13,maximum float32serialization error7.47141626789e-06. Separate-process replay checks all native values/timestamps/layouts and96fixed label-blind original-video gray pairs,flow arrays and serialized descriptors. All96arrays match exactly;independent sample float64 error1.27897692437e-13.

NPZ feature/sample caches are local and regenerable. Code,protocol,receipts,actual logs,independent checks and this publication guard are shared in Git. Deterministic flow is estimated motion,not verified hand/object dynamics. Nominal index/4targets are not exact decoderPTS. No F1,recall,IoU or robot-control latency is established by feature preparation.

A later detector needs a separately frozen temporal adapter/grid,outer-fold/source-group exclusion,unchanged human density,independent matching and actual scene review. Primary1sF185%remains unmet;prior observed53.6408%F1and separate-policy60.3761%IoUare unchanged.
