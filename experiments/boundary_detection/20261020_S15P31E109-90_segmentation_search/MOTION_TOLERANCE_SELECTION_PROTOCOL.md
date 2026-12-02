# Separate W58 training selection for 1s and 3s

Use only fully published W58classical-motion score curves and unchanged4,556configurations;original32videos/22groups/451segments/419boundaries and four source-group folds. No new cue,encoder/head/API,GT timestamp,density adjustment or inference access to queryGT/counts.

For every outer fold,decode each existing setting on every query with that fold?s verified source-group-excluded scores. Store1s/3s maximum one-to-one cardinalities and deduplicated cutsets. Select microF1 separately at1s and3s on outer-training queries;stable configuration-ID ties. Main plus25restricted conditions give26policy scopes. Training feature/label reuse and repeated development exposure remain limitations.

Require exact original1s choices and all832selected1s arrays,plus all145,792heldout count rows and64original frozen controls. Expected583,168outer-query/config rows;36,448training ranks;208choices;1,664selected arrays;3,328selected evaluation rows and104summaries. Evaluate each selected policy at both1s and3s;keep1sF185%as primary,without substituting3s or any oracle choices.

Independent checks:NetworkX matching on every deduplicated cutset at both tolerances;replay all583,168associations;exact Fraction training choices/ranks;all selected unique utility optima;all selected boundary metrics and104summaries. Preserve actual producer/check logs,source and published-input hashes,failures and any changes needed to make the declared scene selection available. Review actual original-frame samples before final publication;do not claim new detector/feature-run completion from a tolerance supplement. No automatic retry or overwrite.
