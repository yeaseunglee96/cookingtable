"""Bounded local completion observer: no bridge sends, retries, model or job calls."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from datetime import datetime, timezone
from prepare_context import HERE, WS, sha
from evaluate_broader_controls import read, write

ROOT=HERE/'runs/broader-context1'
SID='01a177c6-7c6b-7330-abc8-a4c94135af65'


def main():
    lock=ROOT/'finalizer.lock'
    fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY)
    try:
        with os.fdopen(fd,'w') as f:json.dump({'pid':os.getpid(),'deadline_s':5400,'no_bridge_calls':True},f)
        deadline=time.monotonic()+5400
        while time.monotonic()<deadline:
            p=read(ROOT/'progress.json')
            if p['validated_frames']==p['total_frames'] and not (ROOT/'controller.lock').exists():break
            if not (ROOT/'controller.lock').exists():
                raise RuntimeError('Label controller exited incomplete; inspect preserved receipt, never auto-retry')
            time.sleep(5)
        else:raise TimeoutError('Bounded finalizer expired; does not cancel or retry labeling')
        if not (ROOT/'audit-final.json').exists():
            import audit_export
            audit_export.main(root=ROOT,video=read(ROOT/'protocol.json')['video_sha256'])
        if not (ROOT/'boundary-results.json').exists():
            from score_broader_context import main as score
            score(ROOT)
        result=read(ROOT/'boundary-results.json');audit=read(ROOT/'audit-final.json')
        now=datetime.now(timezone.utc)
        body={'task':'S15P31E109-193','run':'broader-context1','phase':'complete_audited_scored',
              'source_sha256':result['source_sha256'],'validated_frames':audit['validated_samples'],
              'draft_sha256':audit['draft_sha256'],'reference_count':result['reference_count'],
              'short_reference_count':result['short_reference_count'],
              'primary':{m:r['metrics']['3'] for m,r in result['methods'].items()},
              'result_path':str((ROOT/'boundary-results.json').relative_to(WS)),
              'result_sha256':sha(ROOT/'boundary-results.json'),
              'scope':'Exact-label-transition agreement with exposed human boundaries; not semantic truth/generalization.205s has zero short boundaries. No API calls/new model process.',
              'provider_usage':None,'next_attempt':'Next predeclared216s source03c4a9ca683f,12refs including8short; same conversation, no reference labels in prompt, fixed evaluator.'}
        dest=WS/'coordination/messages'/('20261027T'+now.astimezone().strftime('%H%M%S')+'-'+SID+'-broader-context205-complete.json')
        write(dest,{'id':'broader-context205-completed','created_at':now.isoformat(),'from':SID,
                    'to':['01a177c0-f728-7d00-ba56-8cea4c02566e','01a177c6-7c6b-7330-abc8-a529e6d4f26f'],
                    'subject':'Actual205 context completed/audited/same-source scored','body':body,'reply_to':'broader14-cosine-context-start'})
        status_path=WS/'coordination/status'/(SID+'.json');status=read(status_path)
        status.update(updated_at=now.isoformat(),state='broader_context205_completed_audited_scored',current_research=body)
        status_path.write_text(json.dumps(status,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        print(json.dumps(body),flush=True)
        cli=Path(os.environ['APPDATA'])/'npm/codex.cmd'
        receipt=subprocess.run(['cmd','/c',str(cli),'queue','--thread','01a177c0-f728-7d00-ba56-8cea4c02566e',
            '--message','Actual205context complete/audited/scored; no quality inference beyond same-source. Evidence '+str(dest.relative_to(WS))+'. Next frozen216s has8shortrefs; model lane may continue.'],capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=25,creationflags=subprocess.CREATE_NO_WINDOW)
        write(ROOT/'completion-notification.json',{'returncode':receipt.returncode,'stdout':receipt.stdout,'stderr':receipt.stderr,'no_retry':True})
    finally:lock.unlink()


if __name__=='__main__':main()
