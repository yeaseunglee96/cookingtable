"""Until-cutoff queue: new validated Teacher batch -> controlled160 + continued40."""
import argparse
import json
import re
import subprocess
import sys
import time
import traceback
from datetime import datetime
from pathlib import Path

HERE=Path(__file__).resolve().parent
BASE=HERE.parent


def read(p):return json.loads(p.read_text(encoding='utf-8'))


def write(status):
    status['updated_local']=datetime.now().astimezone().isoformat()
    tmp=HERE/'continuous_status.tmp';tmp.write_text(json.dumps(status,ensure_ascii=False,indent=2),encoding='utf-8')
    tmp.replace(HERE/'continuous_status.json')
    with (HERE/'continuous_events.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps(status,ensure_ascii=False)+'\n')


def latest(prefix):
    entries=[p for p in (HERE/'runs').iterdir() if p.is_dir() and re.fullmatch(prefix+r'\d+',p.name)
             and (p/'status.json').exists() and read(p/'status.json')['status']=='completed']
    return max(entries,key=lambda p:int(p.name.split('_v')[-1])).name if entries else None


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--until',default='2026-10-20T17:39:00+09:00')
    args=parser.parse_args();until=datetime.fromisoformat(args.until)
    logs=HERE/'continuous_logs';logs.mkdir(exist_ok=True)
    status=dict(status='running',until=args.until,latest_controlled=latest('teacher_aux_v'),latest_stream=latest('stream_aux_v'),
                test_evaluations=0,policy='At least3 new validated train Teacher responses; controlled160 and actual-weight continuation40 in separate runs')
    def command(stage,argv):
        status.update(stage=stage,next_command=[sys.executable,*argv]);write(status)
        file=logs/(datetime.now().strftime('%Y%m%dT%H%M%S')+'_'+stage+'.log')
        with file.open('w',encoding='utf-8') as f:
            process=subprocess.run([sys.executable,*argv],cwd=str(HERE.parent.parents[2]),stdout=f,stderr=subprocess.STDOUT)
        if process.returncode:
            raise RuntimeError(f'{stage} failed ({process.returncode}), preserved {file}')
    def script(name):return str(HERE/name)
    try:
        while datetime.now().astimezone()<until:
            root_state=read(BASE/'state.json')
            if root_state.get('stop_requested') or (HERE/'signals/STOP_CONTINUOUS').exists():
                status['reason']='stop_requested';break
            last=status['latest_controlled'];lastmeta=read(HERE/'datasets'/read(HERE/'runs'/last/'config.json')['dataset']/'metadata.json')
            used={t['job_id'] for t in lastmeta['teacher_inputs']};eligible=set()
            for jid,record in root_state['jobs'].items():
                if record.get('status')=='teacher_validated':
                    job=read(BASE/record['request_path'])
                    if job['split']=='train':eligible.add(jid)
            status.update(stage='waiting_new_teacher',validated_jobs=len(eligible),used_jobs=len(used),new_jobs=len(eligible-used),next_command='Await at least3 newly validated train responses')
            write(status)
            if len(eligible-used)<3:
                time.sleep(5);continue
            number=int(last.split('_v')[-1])+1;dataset='teacher_aux_v'+str(number)
            if (HERE/'datasets'/dataset).exists():raise RuntimeError('Version exists; inspect previous interrupted stage before restarting queue')
            command('prepare_'+dataset,[script('prepare_from_cache.py'),'--dataset',dataset,'--archive-only'])
            command('train_'+dataset,[script('run_student.py'),'train','--dataset',dataset,'--run',dataset,'--stop-file',str(HERE/'signals/STOP_CONTINUOUS')])
            if read(HERE/'runs'/dataset/'status.json')['status']!='completed':status['reason']='controlled_checkpoint_paused';break
            best=read(HERE/'runs'/dataset/'pointers.json')['best']['step']
            command('eval_'+dataset,[script('run_student.py'),'eval','--run',dataset,'--splits','train,val'])
            status['latest_controlled']=dataset;write(status)
            stream='stream_aux_v'+str(int(status['latest_stream'].split('_v')[-1])+1)
            parent=status['latest_stream'];start=read(HERE/'runs'/parent/'pointers.json')['last']['step']
            command('fork_'+stream,[script('fork_dataset.py'),'--source-run',parent,'--dataset',dataset,'--run',stream])
            command('train_'+stream,[script('run_student.py'),'train','--dataset',dataset,'--run',stream,'--resume','--max-steps',str(start+40),'--stop-file',str(HERE/'signals/STOP_CONTINUOUS')])
            if read(HERE/'runs'/stream/'status.json')['status']!='completed':status['reason']='continuation_checkpoint_paused';break
            command('eval_'+stream,[script('run_student.py'),'eval','--run',stream,'--splits','train,val'])
            status['latest_stream']=stream
            command('ledger_'+dataset,[script('update_ledger.py')])
            newmeta=read(HERE/'datasets'/dataset/'metadata.json')
            status.update(stage='cycle_completed',latest_controlled=dataset,latest_stream=stream,teacher_jobs=len(newmeta['teacher_inputs']),
                          teacher_samples=newmeta['teacher_samples'],stream_global_step=start+40,
                          selected_controlled=read(HERE/'model_selection.json')['selected_auxiliary'])
            write(status);print(json.dumps(status,ensure_ascii=False),flush=True)
        status.update(status='stopped_at_checkpoint',reason=status.get('reason','real_clock_cutoff'),no_inflight_child=True)
        write(status);print(json.dumps(status,ensure_ascii=False),flush=True)
    except Exception:
        status.update(status='failed',traceback=traceback.format_exc(),no_inflight_child=True)
        write(status);raise


if __name__=='__main__':main()
