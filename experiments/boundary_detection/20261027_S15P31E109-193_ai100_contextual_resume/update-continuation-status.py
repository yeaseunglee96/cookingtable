import json,pathlib
p=pathlib.Path('continuation-status.json'); d=json.loads(p.read_text(encoding='utf-8')); d['updated_at_utc']='2026-10-27T16:15:00Z'
for x in d['runs']:
 if x['run']=='r8': x['validated_core_samples']=512; x['validated_clip_samples']=512; x['pending_range']=[512,543]; x['pending_dispatch']=None; x['status']='core512_next_dispatch_console_not_idle'; x['last_validated_range']=[480,511]; x['reason']='core480-511 correction accepted; next dispatch refused before sending because console input is not empty'
 if x['run']=='r10': x['validated_core_samples']=128; x['validated_clip_samples']=128; x['pending_range']=[128,159]; x['pending_dispatch']='1bbaab8e-b7ad-4684-897d-d65540090a68'; x['last_validated_range']=[96,127]; x['prepared_through_sample']=159; x['status']='in_progress'
p.write_text(json.dumps(d,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
