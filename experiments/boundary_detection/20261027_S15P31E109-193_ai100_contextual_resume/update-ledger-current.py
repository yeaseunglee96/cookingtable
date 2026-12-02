import json,pathlib,datetime
p=pathlib.Path('continuation-status.json'); d=json.loads(p.read_text(encoding='utf-8-sig'))
now='2026-10-27T15:45:00Z'; d['updated_at_utc']=now
for x in d['runs']:
 if x['run']=='r1':
  x.update(status='clip04_chunk_pending',validated_clip_samples=334,current_clip='clip04 [360,480) core0-31 and32-63 complete; core64-95 pending',pending_range=[64,95],pending_dispatch='de2e7c0a-18a0-4fef-8ea4-fba172b556b0',console_pid=11168,last_validated_range=[32,63],reason='clip03 complete; clip04 scene reset and core0-63 validated in same original conversation')
 if x['run']=='r8':
  x.update(status='in_progress',validated_clip_samples=416,validated_core_samples=416,pending_range=[416,447],pending_dispatch='254e4169-4828-4871-bf92-2c44650de984',console_pid=14144,last_validated_range=[384,415],reason='corrected 384-415 exact-frame QC; unsupported pick_up pot at407 removed; next chunk submitted same conversation')
 if x['run']=='r10':
  x.update(status='first_chunk_pending',validated_clip_samples=0,validated_core_samples=0,pending_range=[0,31],pending_dispatch='81ca1285-c75d-4f34-97c5-78e1107eaec9',console_pid=11212,prepared_through_sample=63,prepared_pts=[16.8,79.8],reason='eligible TRAIN ordinal20; first chunk pending; frames0-63 extracted and hashes/PTS captured')
p.write_text(json.dumps(d,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
