import json,pathlib
base=pathlib.Path('.')
files=[]
for run in ['r8','r1_clip04','r10']:
 p=base/'runs'/run
 files += [x for x in p.glob('*.json') if x.name.startswith(('chunk-001','chunk-002','chunk-003','chunk-013','progress'))]
for f in files:
 try:
  s=f.read_text(encoding='utf-8-sig')
  if s.endswith('\\n'): s=s[:-2]
  data=json.loads(s)
  f.write_text(json.dumps(data,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
  print('ok',f)
 except Exception as e: print('skip',f,e)
