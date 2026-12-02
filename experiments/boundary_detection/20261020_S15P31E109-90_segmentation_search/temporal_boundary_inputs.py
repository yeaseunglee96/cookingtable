"""Float64 exact-time features;strict outer-training event/background references."""
import json
import numpy as np
from search import HERE,ROOT,sha
from segment_template_energy import FeatureMoments
from temporal_bin_features import temporal_bins
from temporal_boundary_banks import boundary_bank


class TemporalBoundaryInputs:
    def __init__(self,archive):
        self.archive=archive
        self.folder=HERE/'feature_sets/20261021_projected_temporal_bins_v1'
        published=json.loads((self.folder/'publication_validation.json').read_text())
        assert published['status']=='passed' and not published['completed_detector_benchmark']
        assert all(sha(self.folder/n)==h for n,h in published['hashes'].items())
        p=json.loads((self.folder/'protocol.json').read_text())
        assert all(sha(HERE/n)==h for n,h in p['source_hashes'].items())
        parent=HERE/'feature_sets'/p['source_feature_set']
        assert sha(parent/'publication_validation.json')==p['source_publication_sha256']
        assert all(sha(parent/n)==h for n,h in p['source_metadata_hashes'].items())
        self.items={i['id']:i for i in archive.protocol['inputs']}
        media=[{k:i[k] for k in ['id','video','video_sha256','duration_s']} for i in archive.protocol['inputs']]
        assert p['inputs']==media
        self.folds=archive.protocol['fold_by_video'];self.groups={v:i['source_group'] for v,i in self.items.items()}
        self.views=list(p['views']);self.windows=p['half_widths_s'];assert set(self.views)=={'positioned','sorted','global_projected'} and self.windows==[1,2,4]
        records=json.loads((self.folder/'receipts.json').read_text());norms=json.loads((self.folder/'normalizers.json').read_text())
        assert len(records)==32 and set(records)==set(self.items)==set(p['source_records'])
        self.moments={}
        for vid,record in records.items():
            assert sha(ROOT/record['source'])==record['sha256']
            source=p['source_records'][vid];assert sha(ROOT/source['source'])==source['sha256']==record['parent_cache_sha256']
            with np.load(ROOT/source['source']) as arrays:
                times=arrays['times'].astype(float);np.testing.assert_array_equal(times,np.arange(len(times))/2)
                for view in self.views:
                    m=FeatureMoments(times,arrays[view].astype(float),self.items[vid]['duration_s'])
                    np.testing.assert_array_equal(m.center,norms[vid][view]['center'])
                    assert m.scale==norms[vid][view]['scale'] and m.variance==norms[vid][view]['variance']
                    self.moments[vid,view]=m
        # Reading hashes is not using held-out GT to construct a reference bank.
        assert all(sha(ROOT/i['label'])==i['label_sha256'] for i in self.items.values())
        self.banks={};self.references={}
        old=json.loads((archive.folder/'reference_pools.json').read_text())
        oldrefs={(r['outer_fold'],r['query_video']):r['reference_videos'] for r in old}
        for fold in sorted(set(self.folds.values())):
            for vid,item in sorted(self.items.items()):
                refs=sorted(v for v in self.items if self.folds[v]!=fold and self.groups[v]!=self.groups[vid])
                assert refs==oldrefs[fold,vid];self.references[fold,vid]=refs
                if self.folds[vid]==fold:continue
                self.banks[fold,vid]=boundary_bank([b['time_s'] for b in item['boundaries']],archive.anchors[fold,vid],item['duration_s'])
        assert len(self.banks)==96 and len(self.references)==128 and len(set(self.groups.values()))==22
        self.receipt=dict(temporal_feature_set=self.folder.name,temporal_publication_sha256=sha(self.folder/'publication_validation.json'),
            temporal_metadata_hashes=published['hashes'],temporal_records=records,parent_feature_set=parent.name,
            parent_publication_sha256=sha(parent/'publication_validation.json'),parent_metadata_hashes=p['source_metadata_hashes'],
            parent_records=p['source_records'],score_archive=archive.receipt,reference_pools_sha256=sha(archive.folder/'reference_pools.json'),
            normalizers=96,outer_training_banks=96,query_reference_pools=128,
            scope='Float64 exact candidate/reference descriptors from approved parent float32cache. Only outer-training GT creates banks;query source group excluded. No timestamp/count/label edits,new decoder/encoder/head or paid calls. Training-feature label reuse and development exposure remain explicit.')

    def features(self,vid,view,window,times):
        times=np.asarray(times,float);m=self.moments[vid,view]
        return temporal_bins(m,times,window) if len(times) else np.empty((0,3*m.values.shape[1]))

    def query_features(self,fold,vid,view,window):
        return self.features(vid,view,window,self.archive.anchors[fold,vid])

    def bank_features(self,fold,vid,view,window):
        assert self.folds[vid]!=fold
        b=self.banks[fold,vid]
        times=np.unique(np.r_[b['positive_times'],b['augmented_times'],*b['negatives'].values()])
        return dict(times=times,values=self.features(vid,view,window,times),
            positive_indices=np.searchsorted(times,b['positive_times']),
            augmented_indices=np.searchsorted(times,b['augmented_times']),
            augmented_event_index=b['augmented_event_index'],
            negative_indices={mode:np.searchsorted(times,t) for mode,t in b['negatives'].items()})

    def pool_banks(self,fold,query):
        refs=self.references[fold,query]
        assert all(self.folds[v]!=fold and self.groups[v]!=self.groups[query] for v in refs)
        return [(v,self.banks[fold,v]) for v in refs]
