"""Published frozen-frame moments and strictly outer-training human segment cases."""
import json
import numpy as np
from search import HERE,ROOT,sha
from segment_template_energy import FeatureMoments
from border_change_model import FrozenJointControls


def segment_cases(moments,segments,rounding_tolerance):
    starts=np.asarray([s['start_s'] for s in segments],float);ends=np.asarray([s['end_s'] for s in segments],float)
    assert np.all(ends>starts) and np.all(starts>=-rounding_tolerance) and np.all(ends<=moments.duration+rounding_tolerance)
    observed_starts=np.maximum(0,starts);observed_ends=np.minimum(moments.duration,ends)
    integrals,squares,observed_durations=moments.spans(observed_starts,observed_ends)
    return dict(centroids=integrals/observed_durations[:,None],durations=ends-starts,starts=observed_starts.tolist(),ends=observed_ends.tolist(),original_starts=starts.tolist(),original_ends=ends.tolist(),
        clipped_instances=int(np.sum((starts!=observed_starts)|(ends!=observed_ends))),maximum_rounding_s=float(max(np.max(observed_starts-starts),np.max(ends-observed_ends))))


class SegmentTemplateInputs:
    def __init__(self,archive,cfg):
        folder=HERE/'feature_sets'/cfg['feature_set'];guard=json.loads((folder/'publication_validation.json').read_text())
        assert guard['status']=='passed' and not guard['completed_detector_benchmark']
        assert all(sha(folder/n)==h for n,h in guard['hashes'].items())
        source=json.loads((folder/'protocol.json').read_text())
        media=[{k:r[k] for k in ['id','video','video_sha256','duration_s']} for r in archive.protocol['inputs']]
        assert source['inputs']==media,'Feature manifest intentionally contains media only,never human labels'
        records=json.loads((folder/'receipts.json').read_text());self.items={r['id']:r for r in archive.protocol['inputs']}
        assert set(records)==set(self.items)
        self.folds=archive.protocol['fold_by_video'];self.groups={v:r['source_group'] for v,r in self.items.items()}
        self.controls=FrozenJointControls(archive,cfg);self.moments={};self.banks={};self.references={}
        for vid,record in records.items():
            path=ROOT/record['source'];assert sha(path)==record['sha256']
            with np.load(path) as arrays:times=arrays['times'].astype(float);x=arrays['dino_mean'].astype(float)
            np.testing.assert_array_equal(times,np.arange(len(times))/2);assert x.shape==(len(times),768)
            self.moments[vid]=FeatureMoments(times,x,self.items[vid]['duration_s'])
        for fold in sorted(set(self.folds.values())):
            for vid in sorted(self.items):
                refs=sorted(r for r in self.items if self.folds[r]!=fold and self.groups[r]!=self.groups[vid])
                assert refs==self.controls.old.references[fold,vid];self.references[fold,vid]=refs
                if self.folds[vid]==fold:continue
                self.banks[fold,vid]=segment_cases(self.moments[vid],self.items[vid]['segments'],cfg['annotation_rounding_tolerance_s'])
        assert len(self.moments)==32 and len(self.banks)==96 and len(self.references)==128
        self.receipt=dict(feature_set=folder.name,publication_sha256=sha(folder/'publication_validation.json'),cache_metadata_hashes={n:sha(folder/n) for n in guard['hashes']},records=records,
            frozen_controls=self.controls.receipt,normalizers=32,outer_training_banks=96,reference_pools=128,prototype_instances=sum(len(b['durations']) for b in self.banks.values()),
            subhalfsecond_template_instances=sum(int(np.sum(b['durations']<.5)) for b in self.banks.values()),
            rounding_clipped_template_instances=sum(b['clipped_instances'] for b in self.banks.values()),maximum_annotation_rounding_s=max(b['maximum_rounding_s'] for b in self.banks.values()),
            scope='Same frozen full-frame2fps vectors;piecewise-constant cells,whole-video unlabeled centering/RMS. No query-fold templates;source-group exclusions. GT segments retain original boundaries/durations. No new decoder/model/head/paid calls;upstream extraction usage retained separately.')

    def prototypes(self,fold,query):
        centers=[];durations=[];sources=[]
        for ref in self.references[fold,query]:
            assert self.folds[ref]!=fold and self.groups[ref]!=self.groups[query]
            bank=self.banks[fold,ref];centers.append(bank['centroids']);durations.append(bank['durations']);sources.extend((ref,i) for i in range(len(bank['durations'])))
        assert centers
        return np.concatenate(centers),np.concatenate(durations),sources
