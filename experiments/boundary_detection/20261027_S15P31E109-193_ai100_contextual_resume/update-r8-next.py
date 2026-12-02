import json,pathlib
run=pathlib.Path('runs/r8'); p=run/'progress.json'; d=json.loads(p.read_text(encoding='utf-8')); 
for x in d.get('validated_chunks_detail',[]):
 if x.get('range_inclusive')==[448,479]: x['output']='chunk-015-final-result.json'; x['raw_receipt']='chunk-015-raw-receipt.json'
d['last_validated_chunk']=next(x for x in d['validated_chunks_detail'] if x.get('range_inclusive')==[448,479]); d['pending_chunk']={'range_inclusive':[480,511],'dispatch_id':'a4256219-b000-4683-bd3f-b5470ba19b28','console_pid':14144,'human_reviewed':False}; d['next_core_sample_index_after_chunk']=480; d['updated_at']='2026-10-27T16:03:57Z'; p.write_text(json.dumps(d,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
(run/'chunk-016-dispatch.json').write_text(json.dumps({'request_id':'a4256219-b000-4683-bd3f-b5470ba19b28','core_range_inclusive':[480,511],'overlap_inclusive':[478,479],'accepted':True,'human_reviewed':False,'console_pid':14144},indent=2)+'\n',encoding='utf-8')
