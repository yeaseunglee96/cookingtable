"""Preserve the frozen 40-video run, then include the newly checked 41st video."""
import json
import subprocess
import sys
import time
from run import ROOT,HERE,dump,sha


def main():
    out=HERE/'runs/20261020_full41_pipeline_v1'
    if out.exists():raise RuntimeError('Pipeline exists')
    out.mkdir(parents=True)
    rel=HERE.relative_to(ROOT).as_posix()
    dependencies=['20261020_features_mobile_diff_remaining_v1','20261020_features_added41_v1',
                  '20261020_dino41_extension_v1','20261020_nonlearned_dino_rbf_41_v1','20261020_full40_dino_v1']
    for dependency in dependencies:
        started=time.monotonic()
        while True:
            path=HERE/'runs'/dependency/'protocol.json'
            if path.exists() and json.loads(path.read_text(encoding='utf-8')).get('status')=='completed':break
            if time.monotonic()-started>7200:raise TimeoutError(dependency)
            dump(out/'status.json',dict(status='waiting',dependency=dependency))
            time.sleep(5)
    receipts=['runs/20261020_features_mobile_diff_cached_v1/receipts.json','runs/20261020_features_mobile_diff_remaining_v1/receipts.json','runs/20261020_features_added41_v1/receipts.json']
    cohort='runs/20261020_cohort_audit_v2/cohort.json'
    commands=[('mobile',[rel+'/train.py','--run','20261020_full41_mobile_v1','--cohort',cohort,'--receipts']+receipts),
              ('dino',[rel+'/train.py','--run','20261020_full41_dino_v1','--cohort',cohort,'--receipts']+receipts+['--vector-receipts','runs/20261020_dino41_extension_v1/receipts.json']),
              ('report',[rel+'/report.py','--run','20261020_full41_comparison_v1','--mobile-run','20261020_full41_mobile_v1','--dino-run','20261020_full41_dino_v1',
                         '--baseline-run','20261020_nonlearned_dino_rbf_41_v1','--cohort',cohort,'--extra-receipts','runs/20261020_features_added41_v1/receipts.json'])]
    for stage,command in commands:
        dump(out/'status.json',dict(status='running',stage=stage,command=command,code_sha256=sha(ROOT/command[0])))
        with (out/(stage+'.log')).open('wb') as log:result=subprocess.run([sys.executable]+command,cwd=ROOT,stdout=log,stderr=subprocess.STDOUT)
        if result.returncode:
            dump(out/'status.json',dict(status='failed',stage=stage,exit_code=result.returncode));raise RuntimeError(stage)
    dump(out/'status.json',dict(status='completed',report='runs/20261020_full41_comparison_v1/report.md'))
    print('41-video extension pipeline completed',flush=True)


if __name__=='__main__':main()
