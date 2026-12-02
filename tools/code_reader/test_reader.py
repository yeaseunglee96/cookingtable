import copy
import json
import tempfile
import threading
import unittest
import server as reader
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from http.server import ThreadingHTTPServer
from server import Handler, HERE, ROOT, PREFIX, ReaderError, digest, load_lesson, read_source, source_path, validate_lesson

class ReaderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.http=ThreadingHTTPServer(('127.0.0.1',0),Handler)
        cls.thread=threading.Thread(target=cls.http.serve_forever,daemon=True);cls.thread.start()
        cls.url='http://127.0.0.1:'+str(cls.http.server_port)
    @classmethod
    def tearDownClass(cls):
        cls.http.shutdown();cls.http.server_close();cls.thread.join()
    def fetch(self,path,headers=None):
        return urlopen(Request(self.url+path,headers=headers or {}))
    def test_real_sources_are_pinned(self):
        keys={file.stem for file in (HERE/'lessons').glob('*.json')} | set(reader.LESSON_ROOTS)
        for key in keys:
            root=reader.LESSON_ROOTS.get(key,ROOT)
            lesson=load_lesson(key,root)
            for key in lesson['sources']:
                data=read_source(lesson,key,root)
                self.assertEqual(data['lines'][0]['number'],data['start_line'])
                self.assertEqual(data['lines'][-1]['number'],data['end_line'])
    def test_api_and_error_contract(self):
        with self.fetch(PREFIX+'/health') as response:
            self.assertFalse(json.load(response)['executes_code'])
        with self.fetch(PREFIX+'/walkthroughs') as response:
            actual={item['id'] for item in json.load(response)['items']}
            expected={file.stem for file in (HERE/'lessons').glob('*.json')} | set(reader.LESSON_ROOTS)
            self.assertEqual(actual,expected)
            self.assertTrue({'S15P31E109-191','S15P31E109-192'}.issubset(actual))
        with self.fetch(PREFIX+'/walkthroughs/S15P31E109-191/sources/command') as response:
            self.assertIn('lines',json.load(response))
        with self.assertRaises(HTTPError) as ctx:
            self.fetch(PREFIX+'/walkthroughs/S15P31E109-191/sources/undeclared')
        self.assertEqual(ctx.exception.code,404)
        self.assertEqual(json.load(ctx.exception)['error']['code'],'not_found')
    def test_source_change_is_not_silently_accepted(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);(root/'app.py').write_text('print(1)\n',encoding='utf-8')
            lesson={'sources':{'main':{'path':'app.py','sha256':digest((root/'app.py').read_bytes()),'start_line':1,'end_line':1}}}
            self.assertEqual(read_source(lesson,'main',root)['lines'][0]['text'],'print(1)')
            (root/'app.py').write_text('print(2)\n',encoding='utf-8')
            with self.assertRaises(ReaderError) as ctx:read_source(lesson,'main',root)
            self.assertEqual(ctx.exception.status,409)
    def test_explicit_lesson_worktree_uses_only_its_own_pinned_sources(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory); lessons=root/'tools/code_reader/lessons';lessons.mkdir(parents=True)
            source=root/'adapter.ts';source.write_text('export const fixture = true;\n',encoding='utf-8')
            lesson=copy.deepcopy(load_lesson('S15P31E109-191'))
            for ref in lesson['sources'].values():
                ref.update(path='adapter.ts',sha256=digest(source.read_bytes()),start_line=1,end_line=1)
            (lessons/'S15P31E109-191.json').write_text(json.dumps(lesson),encoding='utf-8')
            reader.LESSON_ROOTS['S15P31E109-191']=root
            try:
                with self.fetch(PREFIX+'/walkthroughs/S15P31E109-191/sources/command') as response:
                    self.assertEqual(json.load(response)['lines'][0]['text'],'export const fixture = true;')
                source.write_text('changed\n',encoding='utf-8')
                with self.assertRaises(HTTPError) as ctx:self.fetch(PREFIX+'/walkthroughs/S15P31E109-191/sources/command')
                self.assertEqual(ctx.exception.code,409)
            finally:reader.LESSON_ROOTS.pop('S15P31E109-191',None)
    def test_path_and_private_files(self):
        for path in ['../secret.py','.env','tools/.private/key.json',str(ROOT/'AGENTS.md')]:
            with self.assertRaises(ReaderError):source_path(ROOT,path)
        for path in ['Service.java','V1__schema.sql','pom.xml','application.properties','adapter.ts','Screen.tsx']:
            self.assertEqual(source_path(ROOT,path),ROOT/path)
        for path in ['key.pem','app.class','tools/.env','../../Service.java']:
            with self.assertRaises(ReaderError):source_path(ROOT,path)
    def test_host_origin_and_unknown_api(self):
        for headers in [{'Host':'attacker.example'},{'Origin':'https://attacker.example'}]:
            with self.assertRaises(HTTPError) as ctx:self.fetch(PREFIX+'/health',headers)
            self.assertEqual(ctx.exception.code,403)
        with self.assertRaises(HTTPError) as ctx:self.fetch('/api/execute')
        self.assertEqual(ctx.exception.code,404)
    def test_invalid_reference_and_action(self):
        lesson=copy.deepcopy(load_lesson('S15P31E109-191'))
        lesson['steps'][0]['source_ids']=['not-registered']
        with self.assertRaises(ReaderError):validate_lesson(lesson)
        lesson=copy.deepcopy(load_lesson('S15P31E109-191'));lesson['action']['method']='POST'
        with self.assertRaises(ReaderError):validate_lesson(lesson)
    def test_story_markup_is_validated(self):
        lesson=copy.deepcopy(load_lesson('upload-resumable-story'))
        self.assertIn('story',validate_lesson(lesson))
        start=lesson['sources']['create']['start_line']
        for text in ['[[outside|create:'+str(start-1)+']]','[[unknown|nope]]','[[open only','[[x|create:9-1]]']:
            broken=copy.deepcopy(lesson);broken['story']['chapters'][0]['blocks'][0]['text']=text
            with self.assertRaises(ReaderError,msg=text):validate_lesson(broken)
        broken=copy.deepcopy(lesson);broken['story']['chapters'][0]['blocks'].append({'type':'html','text':'<b>x</b>'})
        with self.assertRaises(ReaderError):validate_lesson(broken)
    def test_check_points_are_validated(self):
        lesson=copy.deepcopy(load_lesson('upload-resumable-story'))
        self.assertEqual(len(lesson['story']['checks']),8)
        def broken(change):
            out=copy.deepcopy(lesson);change(out['story']);return out
        first=lambda s:s['chapters'][2]['blocks'][0]  # the session chapter's first paragraph carries quota-under-lock
        cases={
            'undeclared kind':lambda s:s['checks'][0].update(kinds=['style']),
            'no kind':lambda s:s['checks'][0].update(kinds=[]),
            'two-line reason':lambda s:s['checks'][0].update(reason='한 줄\n두 줄'),
            'long reason':lambda s:s['checks'][0].update(reason='가'*201),
            'duplicate id':lambda s:s['checks'].append(dict(s['checks'][0])),
            'declared but not placed':lambda s:s['checks'].append({'id':'nowhere','kinds':['limit'],'reason':'어디에도 없음'}),
            'placed but not declared':lambda s:first(s).update(text=first(s)['text']+' [[x|create:95|!ghost]]'),
            'placed twice':lambda s:first(s).update(text=first(s)['text']+' [[x|create:95|!quota-under-lock]]'),
            'in the lede':lambda s:s.update(lede=s['lede']+' [[x|create:95|!quota-under-lock]]'),
            'bad marker':lambda s:first(s).update(text=first(s)['text']+' [[x|create:95|!Bad_ID]]'),
        }
        for name,change in cases.items():
            with self.assertRaises(ReaderError,msg=name):validate_lesson(broken(change))
        # A fourth marker in one chapter (part already has three) is refused: no flood of warnings.
        def fourth(s):
            s['checks'].append({'id':'fourth','kinds':['failure'],'reason':'네 번째'})
            s['chapters'][3]['blocks'].append({'type':'code','ref':'put-part:158-161','check':'fourth'})
        with self.assertRaises(ReaderError):validate_lesson(broken(fourth))
        # The same marker on a code block in a chapter with room is fine.
        def on_code(s):
            s['checks'].append({'id':'temp-cleanup','kinds':['failure'],'reason':'임시 파일만 지우는지 확인'})
            s['chapters'][4]['blocks'].append({'type':'code','ref':'put-part:158-161','check':'temp-cleanup'})
        self.assertIn('story',validate_lesson(broken(on_code)))
    def test_pinned_commit_serves_the_same_bytes_after_the_file_moves_on(self):
        import subprocess
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);git=lambda *a:subprocess.run(['git','-C',directory,*a],check=True,capture_output=True,text=True).stdout.strip()
            git('init','-q');git('config','user.email','reader@test.invalid');git('config','user.name','reader test')
            (root/'app.py').write_bytes(b'print(1)\n');git('add','app.py');git('commit','-qm','pin')
            head=git('rev-parse','HEAD')
            lesson={'snapshot':{'head':head},'sources':{'main':{'path':'app.py','sha256':digest(b'print(1)\n'),'start_line':1,'end_line':1}}}
            self.assertEqual(read_source(lesson,'main',root)['origin'],'worktree')
            (root/'app.py').write_bytes(b'print(2)\n')
            served=read_source(lesson,'main',root)
            self.assertEqual((served['origin'],served['commit'],served['lines'][0]['text']),('commit',head,'print(1)'))
            reader.SETTINGS['git_snapshots']=False
            try:
                with self.assertRaises(ReaderError) as ctx:read_source(lesson,'main',root)
                self.assertEqual(ctx.exception.status,409)
            finally:reader.SETTINGS['git_snapshots']=True
            # Per-source commit that differs from the lesson's head: each source reads its own commit's bytes.
            (root/'app.py').write_bytes(b'print(4)\n');git('add','app.py');git('commit','-qm','later')
            later=git('rev-parse','HEAD');(root/'app.py').write_bytes(b'print(5)\n')
            both={'snapshot':{'head':later},'sources':{
                'old':{'path':'app.py','sha256':digest(b'print(1)\n'),'start_line':1,'end_line':1,'commit':head},
                'new':{'path':'app.py','sha256':digest(b'print(4)\n'),'start_line':1,'end_line':1}}}
            old=read_source(both,'old',root)
            self.assertEqual((old['origin'],old['commit'],old['lines'][0]['text']),('commit',head,'print(1)'))
            new=read_source(both,'new',root)
            self.assertEqual((new['origin'],new['commit'],new['lines'][0]['text']),('commit',later,'print(4)'))
            lesson['sources']['main']['sha256']=digest(b'print(3)\n')  # bytes that no commit holds
            with self.assertRaises(ReaderError) as ctx:read_source(lesson,'main',root)
            self.assertEqual(ctx.exception.status,409)
    def test_generic_ids_issue_metadata_and_registered_root(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);lessons=root/'walkthroughs';lessons.mkdir()
            (root/'main.go').write_text('package main\n',encoding='utf-8')
            lesson=copy.deepcopy(load_lesson('S15P31E109-191'));lesson.pop('story',None)
            lesson.update(id='my-tool.v2',issues=[{'key':'GH-12'}])
            lesson['action'].update(href='/read/my-tool.v2',walkthrough_id='my-tool.v2')
            for ref in lesson['sources'].values():ref.update(path='main.go',sha256=digest((root/'main.go').read_bytes()),start_line=1,end_line=1)
            (lessons/'my-tool.v2.json').write_text(json.dumps(lesson),encoding='utf-8')
            self.assertEqual(load_lesson('my-tool.v2',root,lessons)['issues'][0]['key'],'GH-12')
            self.assertEqual(read_source(lesson,'command',root)['lines'][0]['text'],'package main')
            for key in ['../x','.hidden','a/b','x'*81]:
                with self.assertRaises(ReaderError):load_lesson(key,root,lessons)
    def test_json_schema_and_openapi_refs(self):
        import jsonschema
        schema=json.loads((HERE/'walkthrough.schema.json').read_text(encoding='utf-8'))
        jsonschema.Draft202012Validator.check_schema(schema)
        for file in (HERE/'lessons').glob('*.json'):
            jsonschema.validate(json.loads(file.read_text(encoding='utf-8')),schema)
        api=json.loads((HERE/'openapi.json').read_text(encoding='utf-8'))
        def walk(node):
            if isinstance(node,dict):
                if '$ref' in node:
                    ref=api
                    for part in node['$ref'][2:].split('/'):ref=ref[part]
                for value in node.values():walk(value)
            elif isinstance(node,list):
                for item in node:walk(item)
        walk(api)

if __name__=='__main__':unittest.main()
