"""Guarded exact-time motion descriptors and original outer-training event banks."""
import json
import numpy as np
from search import HERE,ROOT,sha
from temporal_boundary_inputs import TemporalBoundaryInputs
from temporal_boundary_banks import boundary_bank
from motion_temporal_features import load_moments,descriptor,view_spec,VIEWS,WINDOWS


class MotionBoundaryInputs(TemporalBoundaryInputs):
    def __init__(self,archive):
        # Inherit only query/bank indexing methods;never bypass this publication gate.
        self.archive=archive;self.folder=HERE/'feature_sets/20261021_classical_motion_boundaries_v1'
        guard=json.loads((self.folder/'publication_validation.json').read_text())
        assert guard['status']=='passed_preparation_only' and not guard['completed_detector_benchmark'] and not guard['detector_metrics_computed']
        assert guard['label_inputs']==guard['new_encoder_inference']==guard['new_trainable_heads']==guard['paid_calls']==0
        assert guard['native_frames']==35524 and guard['sampled_flow_arrays_exact']==96
        assert all(sha(self.folder/n)==h for n,h in guard['hashes'].items())
        p=json.loads((self.folder/'protocol.json').read_text());assert all(sha(HERE/n)==h for n,h in p['source_hashes'].items())
        pilot_path=HERE/'diagnostics/20261021_motion_temporal_pilot_v1/receipt.json';pilot=json.loads(pilot_path.read_text())
        assert pilot['status']=='passed_math_preparation_only' and pilot['full_arrays_compared']==18 and pilot['maximum_float64_error']<=1e-9
        assert all(sha(HERE/n)==h for n,h in pilot['source_hashes'].items())
        assert all(sha(pilot_path.parent/n)==h for n,h in pilot['outputs'].items())
        assert pilot['native_protocol_sha256']==sha(self.folder/'protocol.json') and pilot['views']==VIEWS and pilot['half_widths_s']==WINDOWS
        self.items={i['id']:i for i in archive.protocol['inputs']}
        media=[{k:i[k] for k in ['id','video','video_sha256','duration_s']} for i in archive.protocol['inputs']]
        assert p['inputs']==media and len(media)==32
        self.folds=archive.protocol['fold_by_video'];self.groups={v:i['source_group'] for v,i in self.items.items()}
        self.views=VIEWS.copy();self.windows=WINDOWS.copy();self.moments={}
        records=json.loads((self.folder/'receipts.json').read_text());assert len(records)==32 and set(records)==set(self.items)==set(guard['local_cache_manifest'])
        normalizers=0
        for vid,record in records.items():
            expected=guard['local_cache_manifest'][vid];assert all(record[k]==v for k,v in expected.items())
            assert sha(ROOT/record['source'])==record['sha256'] and sha(ROOT/record['sample_source'])==record['sample_sha256']
            loaded=load_moments(ROOT/record['source'],self.items[vid]['duration_s']);assert set(loaded)=={'hof','mbh','joint'}
            normalizers+=len(loaded)
            for view in self.views:
                kind,_=view_spec(view);self.moments[vid,view]=loaded[kind]
        assert normalizers==96
        assert all(sha(ROOT/i['label'])==i['label_sha256'] for i in self.items.values())
        self.banks={};self.references={}
        original=json.loads((archive.folder/'reference_pools.json').read_text())
        oldrefs={(r['outer_fold'],r['query_video']):r['reference_videos'] for r in original}
        for fold in sorted(set(self.folds.values())):
            for vid,item in sorted(self.items.items()):
                refs=sorted(v for v in self.items if self.folds[v]!=fold and self.groups[v]!=self.groups[vid])
                assert refs==oldrefs[fold,vid];self.references[fold,vid]=refs
                if self.folds[vid]==fold:continue
                self.banks[fold,vid]=boundary_bank([b['time_s'] for b in item['boundaries']],archive.anchors[fold,vid],item['duration_s'])
        assert len(self.banks)==96 and len(self.references)==128 and len(set(self.groups.values()))==22
        names=['motion_boundary_inputs.py','motion_temporal_features.py','temporal_boundary_inputs.py','temporal_boundary_banks.py',
            'motion_boundary_features.py','segment_template_energy.py','temporal_bin_features.py','MOTION_TEMPORAL_ADAPTER_PROTOCOL.md','MOTION_BOUNDARY_INPUT_PROTOCOL.md']
        self.receipt=dict(native_feature_set=self.folder.name,native_publication_sha256=sha(self.folder/'publication_validation.json'),
            native_metadata_hashes=guard['hashes'],native_records=records,native_local_cache_manifest=guard['local_cache_manifest'],
            motion_temporal_pilot_sha256=sha(pilot_path),adapter_source_hashes={n:sha(HERE/n) for n in names},
            views=self.views,half_widths_s=self.windows,score_archive=archive.receipt,reference_pools_sha256=sha(archive.folder/'reference_pools.json'),
            raw_normalizers=96,descriptor_forms=6,outer_training_banks=96,query_reference_pools=128,
            scope='Float64 exact-time HOF/MBH profile/contrast descriptors from fully published label-free native caches. Only outer-training labels create reference banks;query outer fold/source group excluded. Native sampling convention explicit,no output/GT timestamp or density change,no new model/head/API. Training-label reuse/development exposure remain explicit.')

    def features(self,vid,view,window,times):
        assert view in self.views and window in self.windows
        _,mode=view_spec(view);m=self.moments[vid,view];times=np.asarray(times,float)
        return descriptor(m,times,window,mode) if len(times) else np.empty((0,3*m.values.shape[1]))

    def inputs_unchanged(self):
        r=self.receipt
        return (sha(self.folder/'publication_validation.json')==r['native_publication_sha256']
            and all(sha(self.folder/n)==h for n,h in r['native_metadata_hashes'].items())
            and all(sha(HERE/n)==h for n,h in r['adapter_source_hashes'].items())
            and all(sha(ROOT/x['source'])==x['sha256'] and sha(ROOT/x['sample_source'])==x['sample_sha256'] for x in r['native_records'].values()))
