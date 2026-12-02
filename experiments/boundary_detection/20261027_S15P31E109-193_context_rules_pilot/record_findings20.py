"""Root-agent visual contrasts; never a human reference or accuracy score."""
import pilot20 as p
import run as base

windows=base.read(p.ROOT/'agent-window-comparison.json')['windows']
cases=[
 (11,'missed_visible_handling',
  'At10 chopsticks approach/contact a yellow piece, and at11 the other hand supports or separates it. All three AGY records say idle. The visible handling change is lost; completed transfer or exact recipe action is not established.'),
 (16,'unsupported_continuation',
  'At81 no hand/contact or water is visible; at82 a hand enters the upper edge and at83 hands carry a pale object over the board. AGY labels all three as observed rinsing fish in sink. The supplied images do not establish rinsing throughout this window; an earlier context must not substitute for current visual evidence.'),
 (18,'preserved_fine_handling_transition',
  'The transport/place/pat_dry records at97/98/99 preserve a visible approach, board placement and pad contact that the older broad interval does not separate. Exact food identity is not independently established.'),
 (19,'preserved_tool_transfer',
  'The gather/lift/remove records at144/145/146 retain visible cloth handling around a strainer. Exact boundary time between1fps images and completeness of intermediate motions remain unknown.'),
 (14,'supported_idle_window',
  'No hand or tool action is visible at30/31/32; AGY idle is consistent with this selected window. A selected idle agreement does not establish full-video precision.')]
records=[]
for ordinal,kind,note in cases:
    w=next(w for w in windows if w['ordinal']==ordinal)
    assert w['AGY_window_complete']
    records.append({'ordinal':ordinal,'original_sha256':w['original_sha256'],
      'clip_sha256':w['clip_sha256'],'samples':w['samples'],
      'AGY_observations':w['AGY_observations'],'protocol_compliant':w['protocol_compliant'],
      'kind':kind,'root_agent_visual_judgment':note,'human_reviewed':False,
      'replacement_reference_eligible':False})
p.write(p.ROOT/'agent-window-findings.json',{
  'scope':'Selected visual contrasts in the frozen20-window59-image inspection; not independent human GT, full-boundary recall, global error rate, or a controlled context ablation.',
  'cases':records,'existing_labels_or_review_flags_changed':False,
  'recommendation':'Retain occurrence-first granularity and defer merging to S3/S4. Before full100 expansion, test stricter current-frame evidence and uncertain/occluded handling; context alone has not removed missed brief handling or unsupported continuation.',
  'rules_modified_during_this_run':False,'independent_precision_recall_F1':None})
