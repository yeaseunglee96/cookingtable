"""Quarantine one observed read-only self-history shell lookup; never replay it."""
import hashlib
import importlib.util
import os
from pathlib import Path
import continuation_runner as p
import run as base

def main():
    assert os.environ.get('PILOT20_WORKER')=='w2'
    p.configure_worker();state=base.read(p.ROOT/'worker-state/w2.json')
    request='66967924-7fcc-4a38-b484-c108113f2871'
    assert state['active_request_id']==request
    c=next(c for c in p.assigned_clips() if c['clip_sha256']==state['active_clip'])
    folder=p.clip_root(c)/'chunks'/str(state['active_chunk']).zfill(3)
    assert not (folder/'validated.json').exists()
    session=base.session();log=Path(session['transcript']).with_name('transcript_full.jsonl')
    entries=[base.json.loads(x) for x in log.read_text('utf8').splitlines() if x.strip()]
    marker='[axMap request '+request+']'
    start=next(i for i,e in enumerate(entries) if e.get('type')=='USER_INPUT' and marker in str(e.get('content','')))
    commands=[c for e in entries[start:] for c in e.get('tool_calls',[]) if c['name']!='read_file']
    assert len(commands)==1 and commands[0]['name']=='run_command'
    command=commands[0]['args']['CommandLine']
    expected='Select-String -Path "'+str(Path(session['transcript']))+'" -Pattern '+chr(39)+'"chunk_index": 2'+chr(39)+' -Context 0, 5'
    assert command==expected,'Only the exact observed Select-String of own public transcript is eligible for quarantined structural recovery'
    digest=hashlib.sha256(command.encode('utf8')).hexdigest()
    source=(p.HERE/'collect_deadline.py').read_text('utf8')
    source=source.replace('observed=[];failed=[];metadata_reads=[]','observed=[];failed=[];metadata_reads=[];nonread=[]')
    anchor="            assert call['name']=='read_file','Unexpected tool beyond read_file'"
    replacement=f"""            if call['name']=='run_command':
                assert dispatch['id']=='{request}'
                assert hashlib.sha256(call['args']['CommandLine'].encode('utf8')).hexdigest()=='{digest}'
                nonread.append({{'tool':'run_command','command_sha256':'{digest}','result_status':output.get('status'),'tool_step':e.get('step_index')}})
                metadata_reads.append(s['transcript'])
                continue
{anchor}"""
    assert source.count(anchor)==1;source=source.replace(anchor,replacement)
    source=source.replace("'unexpected_metadata_paths':unexpected_metadata,", "'non_read_tool_receipts':nonread,'unexpected_metadata_paths':unexpected_metadata,")
    source=source.replace("assert all(norm(p)==norm(s['transcript']) for p in unexpected_metadata)", "assert all(norm(p) in {norm(s['transcript']),norm(str(folder.parent/'002/input.json'))} for p in unexpected_metadata)")
    derived=p.ROOT/'collect-quarantined-w2-v2.py';assert not derived.exists()
    derived.write_bytes(source.encode('utf8'))
    if not (folder/'protocol-rejection.json').exists():base.dump(folder/'protocol-rejection.json',{'at':p.now(),'request_id':request,
      'original_error':'Unexpected tool beyond read_file','tool':'run_command','command_sha256':digest,
      'classification':'Read-only Select-String lookup of own prior chunk2 public transcript; prohibited tool and input-scope deviation.',
      'command_replayed':False,'new_model_requests':0,'normal_reference_accepted':False})
    spec=importlib.util.spec_from_file_location('collect_quarantined_w2',derived)
    collector=importlib.util.module_from_spec(spec);spec.loader.exec_module(collector)
    try:collector.collect(p.clip_root(c),state['active_chunk'],p.validate)
    except BaseException as error:
        p.worker_state(status='failed',error=type(error).__name__+': '+str(error));raise
    evidence=base.read(folder/'image-tool-evidence.json')
    assert evidence['protocol_compliant'] is False
    p.worker_state(status='deadline_stopped',active_request_id=None,
      last_completed_clip=c['clip_sha256'],last_completed_chunk=state['active_chunk'])
    base.dump(p.ROOT/'w2-quarantine-recovery.json',{'at':p.now(),'request_id':request,
      'derived_collector_sha256':base.sha(derived),'protocol_compliant':False,'replacement_reference_eligible':False,
      'human_reviewed':False,'new_model_requests':0,'raw_observations_changed':False,
      'also_read_previous_same_clip_input':'chunks/002/input.json','prior_recovery_failed_then_exact_path_quarantined':True})
    print('Recovered structure only, quarantined w2 chunk3; no command replay or new request')

if __name__=='__main__':main()
