"""Derived attempt ledger. Provider responses and original receipts stay intact."""
import json
import run
def normalize(out):
    rows=[]
    for p in sorted((out/'calls').rglob('receipt.json')):
        r=json.loads(p.read_text(encoding='utf-8'));parent=p.parent
        attempt=int(parent.name.split('_')[-1]) if parent.name.startswith('attempt_') else 0
        rows.append({'receipt_path':p.relative_to(out).as_posix(),'normalized_attempt_index':attempt,'attempt_index_evidence':'attempt directory, otherwise base batch directory','requested_model':r['requested_model'],'actual_model':r.get('actual_model'),'thinking_level':r['thinking_level'],'validated':r['validated'],'elapsed_s':r.get('elapsed_s'),'usage':r.get('usage')})
    run.dump(out/'normalized_call_ledger.json',{'calls':rows,'original_receipts_unchanged':True,'note':'An early retry receipt used default attempt_index=0; this derived ledger uses the unambiguous attempt directory. Recovered parser failure elapsed time remains null.'})
    print('Normalized attempt ledger saved:',len(rows),'actual requests')
if __name__=='__main__':
    for phase in ['s2','s2_finalists']:
        out=run.HERE/'runs/20261016_initial'/phase
        if out.exists():normalize(out)
