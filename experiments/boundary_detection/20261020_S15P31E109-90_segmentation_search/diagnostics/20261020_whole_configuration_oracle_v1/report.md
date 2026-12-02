# Whole-configuration oracle: diagnostic only

**This is not a detector benchmark score.** Query GT selects a whole saved cut set separately for each video. No implementable selector is supplied. Human labels and all cut positions are unchanged.

Across 24 compatible completed32-video runs and 1,748,800 saved score rows (through wave30), the finite-table oracle micro F1 is **73.1%**, TP298, predictions396, reference boundaries419. See [per-run oracles](per_run_oracles.csv), [selected witnesses](selected_oracle_witness.json), [optimization certificate](optimization_trace.json) and [scope/exclusions](receipt.json).

Pareto reduction retains non-dominated TP/prediction-count choices for each video. Dinkelbach optimization maximizes the global ratio; choosing each video's best local F1 is not generally equivalent. A zero global residual certifies the finite saved-table optimum. All32 chosen witnesses were independently matched by sparse bipartite maximum-cardinality matching from their actual saved timestamps. Other table rows retain their original evaluator provenance; this analysis does not independently rematch every candidate timestamp array.

If this value is below85%, choosing one tried configuration per video cannot attain85% within this finite table. This does not rule out mixing/refining cuts,new feature processing or other methods. An oracle above85% would likewise not prove a practical selector can attain it. The videos remain development-exposed,not an independent final evaluation. No new model calls or paid calls.
