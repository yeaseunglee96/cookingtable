"""After cutoff, preserve controller-error history and freeze the final audit."""
import continuation_runner as p
import run as base
import until1740
import report_until1740

def main():
    protocol=base.read(p.ROOT/'protocol.json')
    assert p.now()>=protocol['stop_utc'],'Do not close out before the user cutoff'
    paths=list((p.ROOT/'worker-state').glob('*.json'))
    assert len(paths)==4
    terminal={'deadline_stopped','assigned_complete','deadline_unresolved','failed'}
    assert all(base.read(path)['status'] in terminal for path in paths),'A controller has not yet drained; do not claim stopped'
    backups=p.ROOT/'worker-state-before-final-history'
    changes=[]
    for path in paths:
        state=base.read(path)
        if 'error' not in state:continue
        if state['status']=='failed':continue
        backups.mkdir(exist_ok=True);backup=backups/path.name
        assert not backup.exists()
        backup.write_bytes(path.read_bytes())
        state['previous_controller_error']=state.pop('error')
        state['error_history_note']='Earlier controller/collector failure retained across recovery in the backup; current status is terminal. Protocol rejection and quarantine receipts remain unchanged. No raw label or scope flag changed.'
        p.write(path,state)
        changes.append({'worker':state['worker'],'before_sha256':base.sha(backup),'after_sha256':base.sha(path)})
    until1740.progress()
    summary=report_until1740.summarize()
    p.write(p.ROOT/'closeout-audit.json',{'at':p.now(),'all_four_controllers_terminal':True,
      'completed_originals':summary['completed_originals'],'completed_clips':summary['completed_clips'],
      'validated_chunks':summary['validated_chunks'],'validated_core_images':summary['validated_core_images'],
      'scope_deviation_core_images':summary['scope_deviation_core_images'],'scope_clean_core_images':summary['scope_clean_core_images'],
      'pending_or_rejected_requests':summary['pending_or_rejected_requests'],'worker_history_changes':changes,
      'native_consoles_terminated':False,'raw_labels_changed':False,'human_reviewed':False,
      'overall_AI100_complete':False})
    print('CUTOFF CLOSEOUT',summary['completed_originals'],'originals',summary['validated_core_images'],'core images')

if __name__=='__main__':main()
