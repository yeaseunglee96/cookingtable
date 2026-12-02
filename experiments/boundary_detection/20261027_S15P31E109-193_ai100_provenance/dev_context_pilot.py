"""Next preselected exposed dev video; contextual labeling, not a provider API benchmark.

Only run sends prompts, to the one existing AGY conversation. No reference
labels are placed in inputs; fixed human boundary scoring is a separate step.
"""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path

import train_pilot as pilot
import prepare_context as prep

HERE, WS, OLD = prep.HERE, prep.WS, prep.OLD
ROOT = HERE/'runs/d2'
VIDEO = '714664eea0a8de3b8686b6e2877418079753c187d104798cda96c901fe1409a7'
DEVELOPMENT_ID = 'sha256-714664eea0a8'
pilot.ROOT, pilot.VIDEO, pilot.MAX_BATCHES = ROOT, VIDEO, 10
pilot.context.ROOT = ROOT


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def prepare():
    if (ROOT/'pilot-decision.json').exists():
        assert read(ROOT/'protocol.json')['video_sha256']==VIDEO
        return
    selection = HERE.with_name('20261026_S15P31E109-193_resume_decode')/'runs/decode_abba_v1/protocol.json'
    profiles = read(selection)['profiles']
    assert [x['video_id'] for x in profiles]==['sha256-dccab305e722',DEVELOPMENT_ID,'sha256-cb17d5707819']
    assert profiles[1]['oid']=='sha256:'+VIDEO
    prep.main(root=ROOT,video=VIDEO,development_id=DEVELOPMENT_ID,reference_status=
              'Second member of the already-frozen exposed-development3 decode cohort. Personal-human references already exposed to prior diagnostics; no independent holdout claim. References NOT supplied to AGY. Chosen by prior profile order/next shortest duration, not latest metric quality.')
    protocol=read(ROOT/'protocol.json');request=read(protocol['request_path'])
    assert request['total_samples']==120 and protocol['duration_s']==120
    protocol.update(prompt_policy=pilot.POLICY,controller_dependencies=read(HERE/'controller-dependencies.json'),
                    shared_pilot_sha256=prep.sha(HERE/'train_pilot.py'),runner_sha256=prep.sha(Path(__file__)),
                    original_selection_sha256=prep.sha(selection))
    (ROOT/'protocol.json').write_text(json.dumps(protocol,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    prep.dump(ROOT/'pilot-decision.json',{
        'created_at':datetime.now(timezone.utc).isoformat(),'task':'S15P31E109-193',
        'parent_authorization':'Existing overnight adaptive-loop authorization; one initial acknowledgment preserved.',
        'question':'Does the same guarded contextual-label policy retain fixed exposed-dev boundary agreement on the next preselected120s source, beyond the original107s diagnostic?',
        'source_sha256':VIDEO,'development_id':DEVELOPMENT_ID,'expected_samples':120,
        'max_bridge_label_batches':10,'schema_correction_allowance':0,'unknown_dispatch_auto_retry':False,
        'selection':'Next source in the earlier duration-selected dev3 protocol; prior control/reference outcomes are already exposed, so no blind/independent claim.',
        'prediction_policy':'Same recipe-stage-events/current-video isolation policy as completedc2; no source-specific threshold or label-template tuning.',
        'evaluation_predeclared':'After complete export only: exact adjacent-label string transitions on target grid, frozen personal-human references and original one-to-one matching at1/3/5s;3s primary. Preserve baseline/mobile predictions. No semantic synonym merge or best-tolerance selection.',
        'API_budget':'No new directAPI/RunPod allowance or call. This is authorized existingAGY chronological labeling plus local data-derived boundary diagnostic, not a provider API benchmark.',
        'subscription_usage':'Preserve raw CLI counters and unknown provider calls/billing;10bridge batches is a bounded message limit, not an assumption of10provider calls or a reset of historical limits. Quota/unknown/error stops, no fallback/newmodel process.',
        'trust':'AI prediction drafts are unreviewed. Existing personal-human reference labels are not new review, consensus or independent final truth.',
        'customer_boundary':'120s exceeds60s media cap; never upload/publish this source into current customer contract. Native35case remains separately fixed tocc0b/e6e0e56d/afefa7a8; its actualgrant tuple takes operator priority.'})


def run():
    prepare();protocol=read(ROOT/'protocol.json')
    assert prep.sha(Path(__file__))==protocol['runner_sha256']
    assert prep.sha(HERE/'train_pilot.py')==protocol['shared_pilot_sha256']
    for name,expected in protocol['controller_dependencies'].items():
        assert prep.sha(OLD/name)==expected
    controller=pilot.controller
    controller.ROOT,controller.REPO,controller.WORKSPACE=ROOT,WS/'S15P31E109',WS
    controller.make_chunk,controller.validate=pilot.make_chunk,pilot.validate
    guard=ROOT.parent/'existing-agy-session.lock'
    fd=os.open(guard,os.O_CREAT|os.O_EXCL|os.O_WRONLY)
    try:
        with os.fdopen(fd,'w') as handle:
            json.dump({'pid':os.getpid(),'run_id':'d2','session_id':pilot.context.SESSION,'max_bridge_label_batches':10},handle)
        controller.run()
    finally:
        guard.unlink()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command',choices=['prepare','run','export'])
    command=parser.parse_args().command
    if command=='prepare':prepare()
    elif command=='run':run()
    else:
        import audit_export
        audit_export.main(root=ROOT,video=VIDEO)


if __name__=='__main__':
    main()
