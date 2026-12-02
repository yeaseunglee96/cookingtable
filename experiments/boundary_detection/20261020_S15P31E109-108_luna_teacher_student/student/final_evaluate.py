"""Evaluate exactly the pre-test frozen choices after the real17:40 deadline."""
import hashlib
import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

HERE=Path(__file__).resolve().parent
BASE=HERE.parent


def read(p):return json.loads(p.read_text(encoding='utf-8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    assert datetime.now().astimezone()>=datetime.fromisoformat('2026-10-20T17:40:00+09:00'),'Final evaluation not open'
    frozen_file=BASE/'reports/final_selection_frozen.json';frozen_hash=sha(frozen_file);frozen=read(frozen_file)
    assert frozen['test_consulted'] is False
    out=HERE/'final_evaluation';out.mkdir(exist_ok=False)
    results=[]
    for choice in frozen['selected']:
        name,kind=choice['run'],choice['checkpoint_kind'];run=HERE/'runs'/name
        point=read(run/'pointers.json')[kind];assert point==choice['checkpoint']
        assert sha(run/point['path'])==point['sha256']
        argv=[sys.executable,str(HERE/'run_student.py'),'eval','--run',name,'--checkpoint',kind,'--splits','test']
        log=out/(name+'_'+kind+'.log')
        with log.open('w',encoding='utf-8') as stream:
            result=subprocess.run(argv,stdout=stream,stderr=subprocess.STDOUT)
        assert result.returncode==0,f'Final eval failed, retained {log}'
        evaluation=f'eval_{kind}_step{point["step"]:06d}_test'
        with (out/(name+'_'+kind+'_policy.log')).open('w',encoding='utf-8') as stream:
            result=subprocess.run([sys.executable,str(HERE/'policy_benchmark.py'),'--run',name,'--evaluation',evaluation],stdout=stream,stderr=subprocess.STDOUT)
        assert result.returncode==0,'Policy control failed'
        receipt=read(run/evaluation/'receipt.json');assert receipt['checkpoint_sha256']==point['sha256']
        results.append(dict(run=name,kind=kind,step=point['step'],checkpoint_sha256=point['sha256'],
                            evaluation=evaluation,summary=read(run/evaluation/'summary.json'),
                            receipt_sha256=sha(run/evaluation/'receipt.json'),category=choice['category']))
        print(json.dumps(results[-1],ensure_ascii=False),flush=True)
    assert sha(frozen_file)==frozen_hash,'Frozen selection changed during evaluation'
    record=dict(status='completed',real_finished_local=datetime.now().astimezone().isoformat(),frozen_selection_sha256=frozen_hash,
                code_sha256=sha(Path(__file__)),models=results,test_driven_selection=False,
                note='Already exposed development collection; one fixed source-group held split, not untouched final generalization. No training in this step.')
    (out/'receipt.json').write_text(json.dumps(record,ensure_ascii=False,indent=2),encoding='utf-8')


if __name__=='__main__':main()
