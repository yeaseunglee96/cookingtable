import json,pathlib
p=pathlib.Path('continuation-status.json'); d=json.loads(p.read_text(encoding='utf-8-sig'))
for x in d['runs']:
 if x['run']=='r10': x['status']='initial_chunk_qc_correction_pending'; x['pending_correction']='54c92ebd-c35e-4d88-ae3d-be10deb38af7'; x['pending_range']=[0,31]; x['prepared_through_sample']=95; x['last_validated_range']=None; x['reason']='initial output showed unsupported cook-enters event at clip start; same-console exact-frame correction requested; raw result remains provisional'
d['updated_at_utc']='2026-10-27T15:47:30Z'; p.write_text(json.dumps(d,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
