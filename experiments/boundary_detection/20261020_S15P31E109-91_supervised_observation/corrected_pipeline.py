"""Complete current 41-video study with the corrected internal-boundary definition."""
import json
import subprocess
import sys
import time
from run import ROOT,HERE,dump


def main():
    out=HERE/'runs/20261020_corrected41_pipeline_v2'
    if out.exists():raise RuntimeError('Pipeline exists')
    out.mkdir(parents=True)
    # Let the original runs finish and remain an immutable failure/erratum trail.
    while True:
        p=HERE/'runs/20261020_full41_dino_v1/protocol.json'
        if p.exists() and json.loads(p.read_text(encoding='utf-8')).get('status')=='completed':break
        dump(out/'status.json',dict(status='waiting',dependency='20261020_full41_dino_v1'));time.sleep(5)
    rel=HERE.relative_to(ROOT).as_posix();cohort='runs/20261020_cohort_audit_v2/cohort.json'
    receipts=['runs/20261020_features_mobile_diff_cached_v1/receipts.json','runs/20261020_features_mobile_diff_remaining_v1/receipts.json','runs/20261020_features_added41_v1/receipts.json']
    commands=[('baselines',[rel+'/baselines_v2.py','--run','20261020_nonlearned_dino_rbf_41_v2','--cohort',cohort,'--feature-receipts','runs/20261020_dino41_extension_v1/receipts.json','--reuse-native','runs/20261020_nonlearned_dino_rbf_41_v1/native_rbf_selections.json']),
              ('mobile',[rel+'/train_v2.py','--run','20261020_full41_mobile_v2','--cohort',cohort,'--receipts']+receipts),
              ('dino',[rel+'/train_v2.py','--run','20261020_full41_dino_v2','--cohort',cohort,'--receipts']+receipts+['--vector-receipts','runs/20261020_dino41_extension_v1/receipts.json']),
              ('report',[rel+'/report_v2.py','--run','20261020_full41_comparison_v2','--mobile-run','20261020_full41_mobile_v2','--dino-run','20261020_full41_dino_v2',
                         '--baseline-run','20261020_nonlearned_dino_rbf_41_v2','--cohort',cohort,'--extra-receipts','runs/20261020_features_added41_v1/receipts.json']),
              ('verify_mobile',[rel+'/verify.py','--run','20261020_full41_mobile_v2','--cohort',cohort]),
              ('verify_dino',[rel+'/verify.py','--run','20261020_full41_dino_v2','--cohort',cohort]),
              ('final_models',[rel+'/fit_final.py'])]
    for stage,command in commands:
        dump(out/'status.json',dict(status='running',stage=stage,command=command))
        with (out/(stage+'.log')).open('wb') as log:result=subprocess.run([sys.executable]+command,cwd=ROOT,stdout=log,stderr=subprocess.STDOUT)
        if result.returncode:
            dump(out/'status.json',dict(status='failed',stage=stage,exit_code=result.returncode));raise RuntimeError(stage)
    dump(out/'status.json',dict(status='completed',report='runs/20261020_full41_comparison_v2/report.md'))
    print('Corrected 41-video comparison and final S1 training completed',flush=True)


if __name__=='__main__':main()
