"""Run with CUDA Python: python -m unittest discover -s <experiment>/tests -p test_data.py."""
import copy
import importlib.util
import json
from pathlib import Path
import sys
import subprocess
import tempfile
import unittest

import numpy as np

HERE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE))
import prepare_data as prep
import extract_features as ext


class DataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manifest=json.loads((HERE/'data/frozen/manifest.json').read_text(encoding='utf-8'))
        cls.masks={m['clip_sha256']:m for m in json.loads((HERE/'data/frozen/boundary-supervision.json').read_text(encoding='utf-8'))['clips']}
        cls.selection=json.loads((HERE/'data/selection.json').read_text(encoding='utf-8'))

    def test_independent_selection_and_group_isolation(self):
        sources=prep.select_sources(self.manifest)
        self.assertEqual(sources,self.selection['sources'])
        coordinator=json.loads((HERE/'coordination/input_selection.json').read_text(encoding='utf-8'))
        self.assertEqual(sources,coordinator['sources'])
        self.assertEqual(len(self.selection['clips']),65)
        self.assertEqual(len({s['source_group'] for s in sources}),6)
        by_original={s['original_sha256']:s for s in sources}
        audited={c['clip_sha256']:c for c in coordinator['clips']}
        for clip in self.selection['clips']:
            source=by_original[clip['original_sha256']]
            self.assertEqual(clip['source_key'],source['source_identity'])
            self.assertEqual(clip['source_group'],source['source_group'])
            self.assertEqual(clip['source_url'],source['source_url'])
            self.assertEqual(clip['split'],source['split'])
            for key,value in clip.items():
                self.assertEqual(value,audited[clip['clip_sha256']][key])
        corrupted=copy.deepcopy(self.manifest)
        corrupted['sources']=[s for s in corrupted['sources'] if s['source_group']!='PLhDx3db4BL5DflM1T5tJun_XUg28pEXAz']
        with self.assertRaises(AssertionError):
            prep.select_sources(corrupted)

    def test_all_label_hashes_and_closed_unknown_masks(self):
        total=0
        counts={'train':0,'validation':0,'test':0}
        for clip in self.selection['clips']:
            mask=self.masks[clip['clip_sha256']]
            labels=(HERE/'data/frozen'/clip['labels']).read_bytes()
            project=(HERE/'data/frozen'/clip['project']).read_bytes()
            segments,known=prep.validate_labels(clip,mask,labels,project)
            total+=len(segments);counts[clip['split']]+=len(known)
            unknown=mask['unknown_boundary_intervals_closed_s']
            self.assertFalse(any(a<=t<=b for t in known for a,b in unknown))
            self.assertTrue(all(0<t<clip['duration_s'] for t in known))
            with self.assertRaises(AssertionError):
                prep.validate_labels(clip,mask,labels+b'\n',project)
        self.assertEqual(total,2241)
        self.assertEqual(counts,dict(train=1018,validation=322,test=92))

    def test_spatial_locality_and_first_invalid(self):
        frames=np.zeros((3,224,224,3),np.uint8)
        frames[1:,:60,:60,0]=255
        features,valid=ext.spatial_difference(frames)
        self.assertEqual(features.shape,(3,45))
        np.testing.assert_array_equal(valid,[False,True,True])
        self.assertGreater(features[1,0],0)
        np.testing.assert_array_equal(features[1,5:],np.zeros(40))
        np.testing.assert_array_equal(features[2],np.zeros(45))

    def test_fingerprint_sensitive_to_media_crop_sampling_and_weights(self):
        v=self.selection['clips'][0].copy();v['id']=v['clip_sha256']
        cfg={'weights_sha256':'original','sampling':'1hz'}
        base=ext.fingerprint(v,cfg)[0]
        for field,value in [('id','changed'),('crop_xywh',[1,2,3,4])]:
            other=copy.deepcopy(v);other[field]=value
            self.assertNotEqual(base,ext.fingerprint(other,cfg)[0])
        for field in cfg:
            other=cfg.copy();other[field]='changed'
            self.assertNotEqual(base,ext.fingerprint(v,other)[0])
        other=v.copy();other['split']='test';other['label']='changed'
        self.assertEqual(base,ext.fingerprint(other,cfg)[0])

    def test_actual_pts_no_padding_on_fractional_frame_rate(self):
        with tempfile.TemporaryDirectory(prefix='ai50-pts-') as temp:
            media=Path(temp)/'fractional.mp4'
            subprocess.run([ext.imageio_ffmpeg.get_ffmpeg_exe(),'-hide_banner','-loglevel','error',
                            '-f','lavfi','-i','testsrc=size=64x64:rate=5/3:duration=3',
                            '-c:v','libx264','-pix_fmt','yuv420p','-vsync','0',str(media)],check=True)
            frames,times,_,_=ext.decode(media)
            np.testing.assert_allclose(times,[0.,1.2,2.4],atol=1e-6)
            self.assertEqual(len(frames),3)
            self.assertFalse(np.array_equal(frames[-1],frames[-2]))

    def test_cpu_embedding_replay(self):
        clip=self.selection['clips'][0]
        cid=clip['clip_sha256'];cache=HERE/f'features/{cid}.npz'
        if not cache.exists():
            self.skipTest('First cache not ready')
        frames,_,_,_=ext.decode(HERE/f'data/media/{cid}.mp4')
        torch=ext.torch
        torch.set_num_threads(4)
        model=ext.mobilenet_v3_small(weights=None)
        model.load_state_dict(torch.load(ext.WEIGHTS,map_location='cpu',weights_only=True))
        model=ext.nn.Sequential(model.features,ext.nn.AdaptiveAvgPool2d(1),ext.nn.Flatten(1)).eval()
        mean=torch.tensor([.485,.456,.406])[None,:,None,None]
        std=torch.tensor([.229,.224,.225])[None,:,None,None]
        batch=torch.from_numpy(frames[:4].copy()).permute(0,3,1,2).float()/255
        with torch.inference_mode():
            actual=model((batch-mean)/std).numpy()
        with np.load(cache,allow_pickle=False) as n:
            expected=n['embedding'][:4]
        error=float(np.max(np.abs(actual-expected)))
        self.assertLessEqual(error,1e-4)
        prep.atomic_json(HERE/'data/cpu_embedding_replay.json',dict(id=cid,samples=len(batch),
                         max_absolute_error=error,tolerance=1e-4,device='cpu',
                         cache_sha256=prep.sha(cache),weights_sha256=prep.sha(ext.WEIGHTS)))

    def test_completed_dataset_npz_contract_and_hashes(self):
        path=HERE/'data/dataset.json'
        if not path.exists():
            self.skipTest('Media preparation still running')
        dataset=json.loads(path.read_text(encoding='utf-8'))
        if dataset['preparation_status']!='READY':
            self.skipTest('Feature extraction still running')
        cfg=json.loads((HERE/'features/extractor.json').read_text(encoding='utf-8'))
        for v in dataset['videos']:
            npz=HERE/v['feature_path']
            self.assertEqual(prep.sha(npz),v['feature_sha256'])
            self.assertEqual(prep.sha(HERE/v['media_path']),v['id'])
            fp=ext.fingerprint(v,cfg)[0]
            self.assertEqual(ext.validate_npz(npz,fp),v['sample_count'])
            with self.assertRaises(AssertionError):
                ext.validate_npz(npz,'wrong-fingerprint')
            with np.load(npz,allow_pickle=False) as n:
                self.assertFalse(any(k in n for k in ['labels','split','boundary_times_s','segments']))
                times=n['timestamps_s']
                self.assertLess(times[-1],v['duration_s']+.1)
                self.assertEqual(len(np.unique(np.floor(times+1e-6))),len(times))
        self.assertEqual(prep.sha(HERE/'features/manifest.json'),dataset['feature_manifest_sha256'])


if __name__=='__main__':
    unittest.main()
