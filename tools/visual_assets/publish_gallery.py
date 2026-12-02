"""저장된 관찰만으로 읽기 전용 갤러리를 생성합니다. API 호출은 없습니다."""
import json,re
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];RECORDS=ROOT/'docs/handoffs/S15P31E109-249'
def generate():
 catalog=json.loads((ROOT/'tools/visual_assets/catalog.json').read_text(encoding='utf-8'));receipts=[]
 for p in (RECORDS/'responses').glob('*.json'):
  if p.name.endswith('.raw.json'):continue
  receipts.append(json.loads(p.read_text(encoding='utf-8')))
 changes=json.loads((RECORDS/'revision-plan.json').read_text(encoding='utf-8'))['changes']
 adoption=json.loads((RECORDS/'selection.json').read_text(encoding='utf-8')) if (RECORDS/'selection.json').exists() else {}
 assets=[]
 for a in catalog['assets']:
  assert re.fullmatch('[a-z0-9-]+',a['id'])
  rows=[r for r in receipts if r.get('state')=='accepted' and r['run'].replace('-recovery','').endswith('-'+a['id'])]
  variants=[v for v in ['v1','v2'] if (ROOT/'tools/admin_dashboard/assets/visual-library'/a['id']/f'{v}.png').exists()]
  assets.append(dict(id=a['id'],title=a['title'],priority=a['priority'],sources=a['source_refs'],variants=variants,adopted=adoption.get(a['id'],{}).get('version'),change=changes.get(a['id']),observations=[dict(run=r['run'],summary=r['observation']['summary'],uncertainties=r['observation']['uncertainties'],model=r.get('actual_model')) for r in sorted(rows,key=lambda x:x['started_at'])]))
 accepted=[r for r in receipts if r.get('state')=='accepted'];calls=json.loads((RECORDS/'calls.json').read_text(encoding='utf-8'))
 data=dict(assets=assets,attempts=len(calls),accepted=len(accepted),unknown=len(calls)-len(accepted),knownTokens=sum(r.get('usage',{}).get('totalTokenCount',0) for r in accepted if isinstance(r.get('usage'),dict)),models=sorted({r['actual_model'] for r in accepted if r.get('actual_model')}))
 template=(Path(__file__).parent/'gallery_template.js').read_text(encoding='utf-8')
 (ROOT/'tools/admin_dashboard/asset_library.js').write_bytes(template.replace('__DATA__',json.dumps(data,ensure_ascii=False).replace('<',r'\u003c')).encode())
 print('갤러리 생성:',len(assets),'종,',len(accepted),'관찰')
if __name__=='__main__':generate()
