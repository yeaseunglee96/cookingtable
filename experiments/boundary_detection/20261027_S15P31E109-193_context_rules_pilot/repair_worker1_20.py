"""Explicit second schema repair; preserve rejected attempt, same native console."""
import os
import shutil
import pilot20 as p
assert os.environ.get('PILOT20_WORKER') == 'w1'
p.configure_worker()
clip = next(c for c in p.assigned_clips() if c['clip_sha256'].startswith('4cea83dc'))
folder = p.clip_root(clip)/'chunks/007'
rejected = p.clip_root(clip)/'rejected/chunk007-attempt1'
receipt = p.ROOT/'schema-repair-2.json'
if not receipt.exists():
    assert (folder/'validation-error.json').exists() and not (folder/'validated.json').exists()
    assert not rejected.exists()
    prior = p.base.read(folder/'dispatch.json')
    shutil.move(str(folder), str(rejected))
    p.write(receipt, {'at':p.now(), 'worker':'w1', 'clip':clip['clip_sha256'], 'chunk':7,
      'rejected_request_id':prior['id'], 'reason':'Required schema_version, observation_columns and events missing; runs wrapper substituted. No missing fields inferred or raw labels accepted.',
      'rejected_path':str(rejected.relative_to(p.REPO)), 'same_native_conversation':True,
      'planned_requests':76, 'schema_repair_requests':2, 'revised_request_ceiling':78,
      'rules_or_images_changed':False, 'human_reviewed':False})
try:p.run()
except BaseException as error:
    p.worker_state(status='failed', error=type(error).__name__+': '+str(error))
    raise
