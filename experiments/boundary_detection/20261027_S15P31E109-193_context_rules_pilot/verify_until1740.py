"""Verify frozen source/selection, deadline dispatch and completed-prefix evidence."""
from datetime import datetime
from pathlib import Path
import continuation_runner as p
import run as base
import report_until1740 as report

def main():
    protocol=base.read(p.ROOT/'protocol.json')
    for name,key in [('continuation_runner.py','runner_sha256'),('until1740.py','controller_sha256'),('collect_deadline.py','collector_sha256'),('rules.md','rules_sha256')]:
        assert base.sha(p.HERE/name)==protocol[key]
    assert base.sha(p.ROOT/'selection.json')==protocol['selection_sha256']
    selected=base.read(p.ROOT/'selection.json');plan=base.read(p.ROOT/'parallel-assignment.json')
    prior={o['original_sha256'] for o in base.read(p.HERE/'runs/pilot20-v4/selection.json')['originals']}
    assert not prior.intersection(o['original_sha256'] for o in selected['originals'])
    assert len(plan['workers'])==len({w['pid'] for w in plan['workers'].values()})==4
    clips=p.all_clips();assert len(clips)==94 and len({c['clip_sha256'] for c in clips})==94
    for o in selected['originals']:
        assert len({plan['clip_to_worker'][c['clip_sha256']] for c in o['clips']})==1
    ids=[];after_soft=[];complete=0
    for c in clips:
        root=p.clip_root(c)
        if (root/'preparation-receipt.json').exists():
            assert base.sha(root/'frames.json')==base.read(root/'preparation-receipt.json')['frames_manifest_sha256']
        for folder in (root/'chunks').glob('*'):
            if (folder/'dispatch.json').exists():
                d=base.read(folder/'dispatch.json');ids.append(d['id'])
                created=datetime.fromisoformat(d['createdAt'].replace('Z','+00:00'))
                assert created<datetime.fromisoformat(protocol['stop_utc'])
                if created>=datetime.fromisoformat(protocol['last_dispatch_utc']):after_soft.append(d['id'])
            if (folder/'validated.json').exists():
                complete+=1;e=base.read(folder/'image-tool-evidence.json');v=base.read(folder/'validated.json');m=base.read(folder/'input.json')
                assert [o['sample_index'] for o in v['observations']]==[j['sample_index'] for j in m['jobs']]
                assert e['conversation_id']==p.binding_for_clip(c)['conversation_id']
                if e.get('non_read_tool_receipts'):
                    recovery=base.read(p.ROOT/'w2-quarantine-recovery.json')
                    assert recovery['request_id']==e['request_id']=='66967924-7fcc-4a38-b484-c108113f2871'
                    assert e['protocol_compliant'] is False and v['replacement_reference_eligible'] is False
                    assert base.sha(p.ROOT/'collect-quarantined-w2-v2.py')==recovery['derived_collector_sha256']
    assert len(ids)==len(set(ids))
    summary=report.summarize()
    p.write(p.ROOT/'verification.json',{'at':p.now(),'status':'PASS_CHECKPOINT','dispatched_requests':len(ids),
      'validated_chunks':complete,'source_and_rules_hashes_unchanged':True,'prior20_not_reprocessed':True,
      'after_soft_cutoff_dispatch_ids':after_soft,'no_dispatch_after_hard_deadline':True,
      'old_reference_hashes_verified_for_started_clips':True,'pending_or_rejected':len(summary['pending_or_rejected_requests']),
      'cutoff_reached':summary['cutoff_reached'],'human_reviewed':False,'overall_AI100_complete':False})
    print('CHECKPOINT PASS',len(ids),'requests',complete,'validated chunks')

if __name__=='__main__':main()
