# W61 startup schema recovery, separate v2 execution

The original ba3911b2 producer read score_archive_run from the W60 source config.
That config has no such field:the identity is in its top-level score_archive
receipt and the new W61config. The original run failed with KeyError before
constructing its score archive/model,writing a protocol,or evaluating metrics.
Keep its failed worker/wrapper logs,state,launch and partial execution_failure.json.
It is a real startup failure,not a completed detector or an adverse accuracy result.

Use separate local_prominence_search_v2.py and wrapper,new run directory
20261021_wave61_local_prominence32_v2,new state and log paths. Resolve the identity
from the new config and assert agreement with the published W60score_archive
receipt. No fallback. A source-schema preflight on the actual published protocol
must pass before starting v2. Test wrong and missing archive identities as well.

Keep the original9740grid,model,transform kernel,scalar references and adapter
unchanged. The passed64controls/1440transforms/4320mixtures/4320utility optima and
closed two-step preparation remain applicable;do not rerun or rewrite them.
Bind the prior failure and successful schema preflight in the new wrapper. Do
not overwrite the original folder or describe a failed process as still live.
Original scientific counts,train-only selection and full postrun/scene requirements
remain those of LOCAL_PROMINENCE_SEARCH_PROTOCOL.md. No new encoder/head/API orGT
change. All source changes must be committed before actual v2execution.
