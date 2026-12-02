"""Generate standard JSON Schema and OpenAPI contracts from one schema object."""
import json
from pathlib import Path
HERE=Path(__file__).parent
string={'type':'string','minLength':1}
slug='^[A-Za-z0-9][A-Za-z0-9._-]{0,79}$'
commit={'type':'string','pattern':'^[0-9a-f]{7,64}$'}
# Story text: [[term|source_id:12-18]] opens that pinned range on hover; [[term|source_id:12-18|!check-id]] also marks a check point.
# `code` and **bold** are plain inline marks. Placement rules (each check once, at most 3 per chapter) are enforced by server.py.
text={'type':'string','minLength':1,'maxLength':4000}
ref={'type':'string','pattern':'^[a-z0-9-]+(:[0-9]+(-[0-9]+)?)?$'}
items={'type':'array','minItems':1,'maxItems':30,'items':{'type':'string','minLength':1,'maxLength':1000}}
block={'oneOf':[
 {'type':'object','required':['type','text'],'properties':{'type':{'const':'p'},'text':text}},
 {'type':'object','required':['type','items'],'properties':{'type':{'enum':['list','flow']},'items':items}},
 {'type':'object','required':['type','text'],'properties':{'type':{'const':'callout'},'tone':{'enum':['note','warn']},'text':text}},
 {'type':'object','required':['type','ref'],'properties':{'type':{'const':'code'},'ref':ref,'caption':{'type':'string','minLength':1,'maxLength':400},'check':{'type':'string','pattern':'^[a-z0-9-]{1,60}$'}}},
 {'type':'object','required':['type','question','answer'],'properties':{'type':{'const':'qa'},'question':string,'answer':text}}]}
check={'type':'object','required':['id','kinds','reason'],'properties':{'id':{'type':'string','pattern':'^[a-z0-9-]{1,60}$'},
 'kinds':{'type':'array','minItems':1,'uniqueItems':True,'items':{'enum':['security','data-write','limit','failure']}},'reason':{'type':'string','minLength':1,'maxLength':200,'pattern':'^[^\n]+$'}}}
story={'type':'object','required':['chapters'],'properties':{'lede':text,'checks':{'type':'array','maxItems':120,'items':check},'chapters':{'type':'array','minItems':1,'maxItems':40,'items':{'type':'object','required':['id','title','blocks'],
 'properties':{'id':{'type':'string','pattern':'^[a-z0-9-]{1,60}$'},'kicker':{'type':'string','minLength':1,'maxLength':80},'title':{'type':'string','minLength':1,'maxLength':200},'blocks':{'type':'array','minItems':1,'maxItems':80,'items':block}}}}}}
issue={'type':'object','required':['key'],'properties':{'key':{'type':'string','pattern':'^[A-Za-z0-9][A-Za-z0-9._#/-]{0,79}$'},'url':{'type':'string','format':'uri'},'relation':string}}
schema={
 '$schema':'https://json-schema.org/draft/2020-12/schema', '$id':'https://robotable.local/contracts/code-reading/walkthrough-1.0.json',
 'title':'Code reading walkthrough v1', 'type':'object',
 'required':['schema_version','id','title','snapshot','sources','steps','edges','action'],
 'properties':{
  'schema_version':{'enum':['1.0','1.1']},'id':{'type':'string','pattern':slug},'title':string,'jira_url':{'type':'string','format':'uri'},
  'snapshot':{'type':'object','required':['head','dirty','digest','mode'],'properties':{'head':{'type':'string','pattern':'^[a-f0-9]{7,64}$'},'dirty':{'type':'boolean'},'digest':{'$ref':'#/$defs/hash'},'mode':{'enum':['worktree-file-hashes','commit-file-hashes']}}},
  'sources':{'type':'object','minProperties':1,'propertyNames':{'pattern':'^[a-z0-9-]+$'},'additionalProperties':{'$ref':'#/$defs/source'}},
  'steps':{'type':'array','minItems':1,'items':{'type':'object','required':['id','title','explanation','source_ids','question','answer','next'],'properties':{**{k:string for k in ['id','title','explanation','input','output','reason','question','answer']},'source_ids':{'type':'array','minItems':1,'items':string},'next':{'type':'array','items':string}}}},
  'edges':{'type':'array','items':{'type':'object','required':['from','to','kind','source_ids','explanation'],'properties':{'from':string,'to':string,'kind':{'enum':['calls','imports','embeds','http','data_flow','reading_order']},'source_ids':{'type':'array','minItems':1,'items':string},'explanation':string}}},
  'action':{'type':'object','required':['type','method','href','walkthrough_id','snapshot_digest'],'properties':{'type':{'const':'code_reading.open'},'method':{'const':'GET'},'href':{'type':'string','pattern':'^/read/[A-Za-z0-9][A-Za-z0-9._-]{0,79}$'},'walkthrough_id':string,'snapshot_digest':{'$ref':'#/$defs/hash'}}},
  'limitations':{'type':'array','items':string},'issues':{'type':'array','items':issue},'story':story},
 '$defs':{'hash':{'type':'string','pattern':'^[a-f0-9]{64}$'},'source':{'type':'object','required':['path','sha256','start_line','end_line'],'properties':{'path':string,'sha256':{'$ref':'#/$defs/hash'},'start_line':{'type':'integer','minimum':1},'end_line':{'type':'integer','minimum':1},'commit':commit}}}
}
error={'description':'Error response','content':{'application/json':{'schema':{'type':'object','required':['error'],'properties':{'error':{'type':'object','required':['code','message'],'properties':{'code':string,'message':string}}}}}}}
source={'allOf':[{'$ref':'#/components/schemas/SourceRef'},{'type':'object','required':['source_id','lines'],'properties':{'source_id':string,'origin':{'enum':['worktree','commit']},'commit':commit,'lines':{'type':'array','items':{'type':'object','required':['number','text'],'properties':{'number':{'type':'integer','minimum':1},'text':{'type':'string'}}}}}}]}
def get(operation, result, params=None):
 return {'get':{'operationId':operation, 'parameters':params or [], 'responses':{'200':{'description':'Success','content':{'application/json':{'schema':result}}},**{str(n):error for n in [400,403,404,409,422]}}}}
key={'name':'walkthroughId','in':'path','required':True,'schema':{'type':'string','pattern':slug}}
sid={'name':'sourceId','in':'path','required':True,'schema':{'type':'string','pattern':'^[a-z0-9-]+$'}}
contract={'openapi':'3.1.0','info':{'title':'Robotable Code Reading API','version':'1.0.0','description':'Read-only local API. Never executes source or approves an MR. Pinned bytes come from the checked-out file or, when it moved on, a fixed read-only git cat-file of the pinned commit.'},'servers':[{'url':'http://127.0.0.1:8766'}],
 'paths':{
 '/api/code-reading/v1/health':get('getCodeReadingHealth',{'type':'object','required':['api_version','status','capabilities','executes_code'],'properties':{'api_version':{'const':'1'},'status':{'const':'ok'},'capabilities':{'type':'array','items':string},'executes_code':{'const':False},'site':{'type':'object','properties':{'brand':string}}}}),
 '/api/code-reading/v1/walkthroughs':get('listWalkthroughs',{'type':'object','required':['items'],'properties':{'items':{'type':'array','items':{'type':'object','required':['id','title','snapshot'],'properties':{'id':string,'title':string,'snapshot':schema['properties']['snapshot'],'issues':schema['properties']['issues']}}},'errors':{'type':'array','items':{'type':'object','required':['id','code','message'],'properties':{'id':string,'code':string,'message':string}}}}}),
 '/api/code-reading/v1/walkthroughs/{walkthroughId}':get('getWalkthrough',{'$ref':'#/components/schemas/Walkthrough'},[key]),
 '/api/code-reading/v1/walkthroughs/{walkthroughId}/sources/{sourceId}':get('getPinnedSource',source,[key,sid]),
 '/read/{walkthroughId}':{'get':{'operationId':'openCodeReading','parameters':[key],'responses':{'200':{'description':'Code reading UI','content':{'text/html':{'schema':{'type':'string'}}}}}}}},
 'components':{'schemas':{'Walkthrough':json.loads(json.dumps(schema).replace('#/$defs/','#/components/schemas/')),'hash':schema['$defs']['hash'],'SourceRef':schema['$defs']['source'],'source':schema['$defs']['source']}}}
for name,obj in [('walkthrough.schema.json',schema),('openapi.json',contract)]:
 if name == 'openapi.json':
  obj=json.loads(json.dumps(obj).replace('#/$defs/','#/components/schemas/'))
 (HERE/name).write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline=chr(10))
 print('wrote',name)
