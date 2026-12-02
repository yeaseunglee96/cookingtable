"""Separate historical controller errors from the completed worker status."""
import pilot20 as p
import run as base
assert base.read(p.ROOT/'progress.json')['completed_originals']==20
paths=list((p.ROOT/'worker-state').glob('*.json'))
assert len(paths)==4 and all(base.read(x)['status']=='complete' for x in paths)
backup=p.ROOT/'worker-state-before-final-error-history'
backup.mkdir(exist_ok=True)
changes=[]
for path in paths:
    state=base.read(path)
    if 'error' not in state:continue
    prior=backup/path.name
    assert not prior.exists()
    prior.write_bytes(path.read_bytes())
    state['previous_controller_error']=state.pop('error')
    state['error_history_note']='Failure of an earlier controller, preserved across recovery. All assigned chunks have since been structurally recovered; this does not remove protocol deviations or certify label meaning.'
    p.write(path,state)
    changes.append({'worker':state['worker'],'before_sha256':base.sha(prior),'after_sha256':base.sha(path)})
if changes:p.write(p.ROOT/'worker-error-history-correction.json',{'at':p.now(),'changes':changes,'raw_responses_changed':False,'failures_erased':False})
