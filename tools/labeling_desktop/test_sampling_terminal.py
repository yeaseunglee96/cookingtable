"""No paid calls: fractional grids, cache isolation and portable terminal round trips."""
import copy
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

import cv2
import numpy as np
from ai import parse_observation_text
from core import Document, MODEL, THINKING, PROMPT_VERSION, hash_file, segment, merge_samples
from sampling import rates, count, FrameReader
from terminal import export_request, prepare_import, safe_path
from model_catalog import MODEL_POLICY, catalog


class SamplingTerminal(unittest.TestCase):
    def test_fractional_native_rate_and_short_events(self):
        self.assertEqual(rates(29.97)[-2:], [29., 29.97])
        self.assertEqual(count(1001/29.97,29.97,29.97,1001),1001)
        rows=merge_samples({'0':{'label':'Cooking'},'1':{'label':'Adding salt'},'2':{'label':'Cooking'}},.7,4)
        self.assertEqual([(r['start_s'],r['end_s']) for r in rows],[(0,.25),(.25,.5),(.5,.7)])
        self.assertEqual(len(rows),3)

    def test_cache_contexts_preserve_review_and_original_evidence(self):
        d=Document(2,4,'a'*64);d.author='tester';d.samples={'0':dict(label='Cooking',description='old')}
        d.apply_ai();d.segments=[segment(0,2,'Human edit',True)];d.completed=True
        original=copy.deepcopy(d.segments)
        d.configure_analysis(2);self.assertEqual(d.samples,{})
        self.assertEqual(d.segments,original);self.assertTrue(d.completed)
        d.samples={'0':dict(label='Adding salt',description='new')}
        # Reviewed labels still refer to the old 1fps evidence, not new 2fps data.
        self.assertEqual(d.submission({})['provenance']['ai_evidence']['0']['description'],'old')
        d.configure_analysis(1);self.assertEqual(d.samples['0']['description'],'old')
        d.configure_analysis(2,'terminal','test-terminal',None);self.assertEqual(d.samples,{})
        saved=d.to_dict();restored=Document(2,4,d.sha);restored.restore(saved)
        self.assertEqual(restored.backend,'terminal');self.assertEqual(restored.sampling_fps,2)
        self.assertEqual(restored.segments,original)
        restored.configure_analysis(2);self.assertEqual(restored.samples['0']['description'],'new')

    def fixture(self,root,rate=2):
        video=root/'original.mp4';encoder=cv2.VideoWriter(str(video),cv2.VideoWriter_fourcc(*'mp4v'),4,(64,48))
        for i in range(8):encoder.write(np.full((48,64,3),i*25,np.uint8))
        encoder.release();d=Document(2,4,hash_file(video),8);d.configure_analysis(rate,'terminal','test-terminal',None)
        record=export_request(video,d.to_dict());d.terminal_batches.append(record)
        request=json.loads((root/record['request_path']).read_text(encoding='utf-8'))
        return video,d,record,request

    def response(self,request,job):
        return dict(batch_id=request['batch_id'],video_sha256=request['video_sha256'],
            model=request['model'],thinking_level=request['thinking_level'],prompt_version=request['prompt_version'],
            requested_model=request['model'],requested_thinking_level=request['thinking_level'],
            sampling_fps=request['sampling_fps'],sample_index=job['sample_index'],
            frame_sha256=job['frame_sha256'],prompt_sha256=job['prompt_sha256'],
            label='Cooking' if job['sample_index']!=1 else 'Adding salt',
            description=f'A separate observation for frame {job["sample_index"]}.')

    def test_partial_responses_idempotency_and_unknown_usage(self):
        with tempfile.TemporaryDirectory() as tmp,patch('urllib.request.urlopen',side_effect=AssertionError('Unexpected API call')):
            root=Path(tmp);video,d,record,request=self.fixture(root)
            self.assertEqual([j['time_s'] for j in request['jobs']],[0,.5,1,1.5])
            self.assertEqual([j['source_frame_index'] for j in request['jobs']],[0,2,4,6])
            file=root/'responses.jsonl';rows=[self.response(request,j) for j in request['jobs'][:2]]
            file.write_text('\n'.join(json.dumps(r) for r in rows),encoding='utf-8')
            result=prepare_import(video,d.to_dict(),file)
            self.assertEqual(len(result['updates']),2);self.assertEqual(result['updates']['1']['time_s'],.5)
            self.assertEqual(result['updates']['0']['usage_status'],'unavailable')
            self.assertEqual((root/result['response_file']).read_bytes(),file.read_bytes())
            d.samples.update(result['updates']);again=prepare_import(video,d.to_dict(),file)
            self.assertEqual(again['updates'],{});self.assertEqual(again['skipped'],2)
            before=copy.deepcopy(d.to_dict());rows[0]['description']='conflicting observation'
            file.write_text(json.dumps(rows),encoding='utf-8')
            with self.assertRaises(ValueError):prepare_import(video,d.to_dict(),file)
            self.assertEqual(d.to_dict(),before)
            next_request=export_request(video,d.to_dict())
            remaining=json.loads((root/next_request['request_path']).read_text(encoding='utf-8'))
            self.assertEqual([j['sample_index'] for j in remaining['jobs']],[2,3])

    def test_maximum_rate_exports_every_frame(self):
        with tempfile.TemporaryDirectory() as tmp:
            _,_,_,request=self.fixture(Path(tmp),4)
            self.assertEqual(len(request['jobs']),8)
            self.assertEqual([j['source_frame_index'] for j in request['jobs']],list(range(8)))

    def test_repeat_export_reopens_bundle_and_preserves_response_progress(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);video,d,record,request=self.fixture(root)
            folder=root/Path(record['request_path']).parent
            response=folder/'responses.jsonl';response.write_text(json.dumps(self.response(request,request['jobs'][0])),encoding='utf8')
            before={file.name:file.read_bytes() for file in folder.iterdir() if file.is_file()}
            with patch('terminal.FrameReader',side_effect=AssertionError('Repeated video decoding')):
                again=export_request(video,d.to_dict())
            self.assertEqual(again['batch_id'],record['batch_id']);self.assertTrue(again['reused_request'])
            self.assertEqual((again['reused_frames'],again['extracted_frames']),(4,0))
            self.assertEqual({file.name:file.read_bytes() for file in folder.iterdir() if file.is_file()},before)
            self.assertEqual(len(list(folder.parent.iterdir())),1)
            self.assertEqual(len(prepare_import(video,d.to_dict(),response)['updates']),1)

    def test_model_prompt_changes_and_partial_import_reuse_images_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);video,d,record,request=self.fixture(root)
            folder=root/Path(record['request_path']).parent
            original=(folder/'request.json').read_bytes()
            d.configure_analysis(2,'terminal','other-terminal','high')
            with patch('terminal.FrameReader',side_effect=AssertionError('Model change decoded video')):
                changed=export_request(video,d.to_dict())
            d.terminal_batches.append(changed)
            second=json.loads((root/changed['request_path']).read_text(encoding='utf8'))
            self.assertNotEqual(changed['batch_id'],record['batch_id'])
            self.assertEqual((changed['reused_frames'],changed['extracted_frames']),(4,0))
            self.assertEqual(second['model'],'other-terminal');self.assertEqual(second['thinking_level'],'high')
            self.assertEqual([j['frame_sha256'] for j in second['jobs']],[j['frame_sha256'] for j in request['jobs']])
            response=root/'responses.jsonl';response.write_text(json.dumps(self.response(second,second['jobs'][0])),encoding='utf8')
            d.samples.update(prepare_import(video,d.to_dict(),response)['updates'])
            with patch('terminal.FrameReader',side_effect=AssertionError('Remaining frames decoded video')):
                remaining=export_request(video,d.to_dict())
            self.assertEqual((remaining['reused_frames'],remaining['extracted_frames']),(3,0))
            self.assertEqual([j['sample_index'] for j in json.loads((root/remaining['request_path']).read_text(encoding='utf8'))['jobs']],[1,2,3])
            old_prompt=__import__('terminal').make_prompt
            with patch('terminal.make_prompt',side_effect=lambda *args:old_prompt(*args)+'\nUpdated instruction.'),patch('terminal.FrameReader',side_effect=AssertionError('Prompt change decoded video')):
                updated=export_request(video,d.to_dict())
            self.assertFalse(updated['reused_request']);self.assertEqual(updated['extracted_frames'],0)
            modified=json.loads((root/updated['request_path']).read_text(encoding='utf8'))
            self.assertNotEqual(modified['jobs'][0]['prompt_sha256'],second['jobs'][1]['prompt_sha256'])
            self.assertEqual((folder/'request.json').read_bytes(),original)

    def test_missing_or_corrupt_frame_only_decodes_that_sample(self):
        for corrupt in (False,True):
            with self.subTest(corrupt=corrupt),tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp);video,d,record,request=self.fixture(root)
                folder=root/Path(record['request_path']).parent
                image=folder/request['jobs'][1]['image']
                if corrupt:image.write_bytes(b'corrupt')
                else:image.unlink()
                original=FrameReader.read;decoded=[]
                def read(reader,index,timestamp):
                    decoded.append(index);return original(reader,index,timestamp)
                with patch.object(FrameReader,'read',read):again=export_request(video,d.to_dict())
                self.assertEqual(decoded,[1]);self.assertEqual((again['reused_frames'],again['extracted_frames']),(3,1))
                self.assertNotEqual(again['batch_id'],record['batch_id'])
                self.assertEqual(image.read_bytes() if image.exists() else None,b'corrupt' if corrupt else None)

    def test_partial_export_reuses_saved_frames_on_resume(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);video,d,record,_=self.fixture(root)
            # A new sampling grid must be decoded independently of the old grid.
            d.configure_analysis(4,'terminal','test-terminal',None);cancel=threading.Event()
            def progress(done,total):
                if done==3:cancel.set()
            partial=export_request(video,d.to_dict(),progress,cancel);d.terminal_batches.append(partial)
            self.assertFalse(partial['export_complete']);self.assertEqual(partial['exported_samples'],3)
            self.assertEqual((partial['reused_frames'],partial['extracted_frames']),(0,3))
            original=FrameReader.read;decoded=[]
            def read(reader,index,timestamp):
                decoded.append(index);return original(reader,index,timestamp)
            with patch.object(FrameReader,'read',read):resumed=export_request(video,d.to_dict())
            self.assertTrue(resumed['export_complete']);self.assertEqual(decoded,list(range(3,8)))
            self.assertEqual((resumed['reused_frames'],resumed['extracted_frames']),(3,5))

    def test_tampered_manifest_different_video_or_grid_never_reuses(self):
        for change in ('manifest','video','fps'):
            with self.subTest(change=change),tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp);video,d,record,_=self.fixture(root)
                data=d.to_dict()
                if change=='manifest':(root/record['request_path']).write_text('{}',encoding='utf8')
                elif change=='video':data['sha256']='b'*64
                else:data['sampling_fps']=4
                original=FrameReader.read;decoded=[]
                def read(reader,index,timestamp):
                    decoded.append(index);return original(reader,index,timestamp)
                with patch.object(FrameReader,'read',read):again=export_request(video,data)
                self.assertEqual(again['reused_frames'],0);self.assertEqual(again['extracted_frames'],8 if change=='fps' else 4)
                self.assertEqual(len(decoded),again['exported_samples'])

    def test_wrong_fps_identity_or_image_is_rejected_atomically(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);video,d,record,request=self.fixture(root)
            valid=self.response(request,request['jobs'][0]);file=root/'response.json'
            for key,value in [('sampling_fps',1),('video_sha256','b'*64),('requested_model','other-model'),('frame_sha256','0'*64),('sample_index',99),('batch_id','not-the-request')]:
                row=dict(valid);row[key]=value;file.write_text(json.dumps(row),encoding='utf-8')
                with self.assertRaises(ValueError):prepare_import(video,d.to_dict(),file)
                self.assertEqual(d.samples,{})
            file.write_text(json.dumps(valid),encoding='utf-8')
            image=root/Path(record['request_path']).parent/request['jobs'][0]['image'];image.write_bytes(b'tampered')
            with self.assertRaises(ValueError):prepare_import(video,d.to_dict(),file)
            self.assertEqual(d.samples,{})
            with self.assertRaises(ValueError):safe_path(root,'../outside.jpg')

    def test_actual_model_can_differ_or_be_unknown_without_fabricating_identity(self):
        from observations import collect
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);video,d,record,request=self.fixture(root)
            first=self.response(request,request['jobs'][0]);first.update(model='gpt-6-luna',thinking_level='high')
            second=self.response(request,request['jobs'][1]);second.pop('model');second.pop('thinking_level')
            file=root/'response.json';file.write_text(json.dumps([first,second]),encoding='utf8')
            result=prepare_import(video,d.to_dict(),file);samples=result['updates']
            self.assertEqual(samples['0']['model'],'gpt-6-luna');self.assertEqual(samples['0']['requested_model'],'test-terminal')
            self.assertEqual(samples['0']['thinking_level'],'high');self.assertIsNone(samples['0']['requested_thinking_level'])
            self.assertEqual(samples['1']['model_status'],'unavailable');self.assertIsNone(samples['1']['model'])
            self.assertEqual(result['actual_models'],['gpt-6-luna']);self.assertEqual(d.calls,0)
            d.samples.update(samples);rows=collect(d.to_dict())
            self.assertEqual(rows[0]['model'],'gpt-6-luna');self.assertEqual(rows[0]['requested_model'],'test-terminal')
            self.assertIsNone(rows[1]['model'])
            # Reusing text must not silently rewrite the actual runtime identity.
            first['model']='another-runtime';file.write_text(json.dumps(first),encoding='utf8')
            with self.assertRaises(ValueError):prepare_import(video,d.to_dict(),file)

    def test_old_strict_contract_imports_unchanged_and_new_request_reuses_frames(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);video,d,record,request=self.fixture(root)
            request.pop('model_policy');manifest=root/record['request_path']
            manifest.write_text(json.dumps(request),encoding='utf8');record['request_sha256']=hash_file(manifest)
            before=manifest.read_bytes();response=self.response(request,request['jobs'][0]);file=root/'response.json'
            file.write_text(json.dumps(response),encoding='utf8')
            self.assertEqual(len(prepare_import(video,d.to_dict(),file)['updates']),1)
            response['model']='different';file.write_text(json.dumps(response),encoding='utf8')
            with self.assertRaises(ValueError):prepare_import(video,d.to_dict(),file)
            with patch('terminal.FrameReader',side_effect=AssertionError('Legacy frames decoded')):
                new=export_request(video,d.to_dict())
            self.assertNotEqual(new['batch_id'],record['batch_id']);self.assertEqual(new['reused_frames'],4)
            self.assertEqual(new['model_policy'],MODEL_POLICY);self.assertEqual(manifest.read_bytes(),before)

    def test_public_catalog_hides_internal_models_and_uses_model_specific_effort(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache=Path(tmp)/'models.json'
            cache.write_text(json.dumps(dict(models=[dict(slug='new-codex',display_name='New',visibility='list',supported_reasoning_levels=[dict(effort='high')]),dict(slug='internal',visibility='hide')])),encoding='utf8')
            models={r['id']:r for r in catalog(cache)}
            self.assertIn('new-codex',models);self.assertNotIn('internal',models)
            self.assertNotIn('ultra',models['gpt-6-luna']['efforts']);self.assertIn('ultra',models['gpt-6.1-sol']['efforts'])
            self.assertEqual(models['new-codex']['efforts'],('high',))
            self.assertIn('claude:auto',models);self.assertIn('claude:opusplan',models)
            self.assertIn('claude-fable-5-1',models);self.assertIn('claude-haiku-5-5',models)

    def test_layout_escape_repair_preserves_quoted_observation(self):
        text=r'{\n "label":"Cooking",\n "description":"First line\nSecond line and literal \\n."\n}'
        result=parse_observation_text(text)
        self.assertEqual(result['description'],'First line\nSecond line and literal \\n.')
        self.assertEqual(parse_observation_text('```json\n{"label":"Cooking","description":"Visible contents."}\n```')['label'],'Cooking')


if __name__=='__main__':unittest.main()
