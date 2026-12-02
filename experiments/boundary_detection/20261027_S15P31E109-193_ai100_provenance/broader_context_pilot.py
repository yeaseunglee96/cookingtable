"""Predeclared shortest-source contextual pilot from hash-frozen additional14."""
import argparse
import json
import math
import os
import shutil
from datetime import datetime, timezone
from pathlib import Path
import prepare_context as prep
import train_pilot as pilot

HERE, WS, OLD = prep.HERE, prep.WS, prep.OLD
ROOT = HERE/'runs/broader-context1'
INVENTORY = HERE/'runs/broader-dev14-controls1/protocol.json'
selected = min(pilot.read(INVENTORY)['inventory'], key=lambda x:(x['duration_s'],x['video_sha256']))
VIDEO = selected['video_sha256']
MAX_BATCHES = math.ceil(selected['duration_s']/12)
pilot.ROOT, pilot.VIDEO, pilot.MAX_BATCHES = ROOT, VIDEO, MAX_BATCHES
pilot.context.ROOT = ROOT


def prepare():
    if (ROOT/'pilot-decision.json').exists():
        assert pilot.read(ROOT/'protocol.json')['video_sha256']==VIDEO
        return
    assert not ROOT.exists(), 'Inspect partial preparation; never overwrite'
    free=shutil.disk_usage(WS).free
    assert free >= 200*1024*1024, 'Bounded preparation requires200MiB free, no cleanup authorized'
    prep.main(root=ROOT, video=VIDEO, development_id=selected['id'], development_inventory=INVENTORY,
              reference_status='Authorized frozen human development14, shortest duration/SHA before outputs. This205s source was already exposed to prior dev3 methods; no independent generalization claim. No old labels or human truth supplied to AGY.')
    protocol=pilot.read(ROOT/'protocol.json')
    protocol.update(prompt_policy=pilot.POLICY,controller_dependencies=pilot.read(HERE/'controller-dependencies.json'),
                    shared_pilot_sha256=prep.sha(HERE/'train_pilot.py'),preparer_sha256=prep.sha(HERE/'prepare_context.py'),
                    runner_sha256=prep.sha(Path(__file__)),inventory_sha256=prep.sha(INVENTORY))
    (ROOT/'protocol.json').write_text(json.dumps(protocol,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    prep.dump(ROOT/'pilot-decision.json',{
        'created_at':datetime.now(timezone.utc).isoformat(),'task':'S15P31E109-193',
        'selection':'Parent broader14 protocol shortestduration thenfullsourceSHA, before outputs; no reference quality used.',
        'source_sha256':VIDEO,'development_id':selected['id'],'max_bridge_label_batches':MAX_BATCHES,
        'same_session':pilot.context.SESSION,'same_conversation':pilot.context.CONVERSATION,
        'hypothesis':'Context-preserving visual observation may retain short stages missed by the frozen cached feature producer; evaluation is exact-label-transition boundary agreement, not semantic truth.',
        'evaluation':'On complete export only, exact adjacentlabel changes; frozen same-source human boundaries and original matcher; primary3s,secondary1/5; no synonym fitting.',
        'disk_free_at_prepare':free,'no_truth_in_prompt':True,'schema_correction_allowance':0,
        'new_direct_API_calls':0,'new_model_process':False,'unknown_dispatch_auto_retry':False,
        'usage':'Raw original CLI counters only, actual provider and bill unknown; bounded bridge batches are not provider-call counts or paid-budget reset.',
        'scope':'AI-unreviewed research only,205s not customer-eligible; no upload/publication or sealedfinal.'})


def run():
    prepare()
    protocol=pilot.read(ROOT/'protocol.json')
    for key,path in [('runner_sha256',Path(__file__)),('shared_pilot_sha256',HERE/'train_pilot.py'),('preparer_sha256',HERE/'prepare_context.py')]:
        assert prep.sha(path)==protocol[key]
    for name,expected in protocol['controller_dependencies'].items():assert prep.sha(OLD/name)==expected
    controller=pilot.controller
    controller.ROOT,controller.REPO,controller.WORKSPACE=ROOT,WS/'S15P31E109',WS
    controller.make_chunk,controller.validate=pilot.make_chunk,pilot.validate
    guard=ROOT.parent/'existing-agy-session.lock'
    fd=os.open(guard,os.O_CREAT|os.O_EXCL|os.O_WRONLY)
    try:
        with os.fdopen(fd,'w') as handle:json.dump({'pid':os.getpid(),'run_id':ROOT.name,'session_id':pilot.context.SESSION,'max_batches':MAX_BATCHES},handle)
        controller.run()
    finally:guard.unlink()


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command',choices=['prepare','run','export'])
    command=parser.parse_args().command
    if command=='prepare':prepare()
    elif command=='run':run()
    else:
        import audit_export
        audit_export.main(root=ROOT,video=VIDEO)
