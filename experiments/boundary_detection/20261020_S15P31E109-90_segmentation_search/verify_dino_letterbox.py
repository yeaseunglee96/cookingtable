"""Serialized full/partial cache audit and independently rebuilt sample transforms."""
import argparse
from datetime import datetime,timezone
import json
import math
from pathlib import Path
import time
import numpy as np
from PIL import Image
from search import HERE,ROOT,sha,dump


def read(path):return json.loads(path.read_text())


def stable(folder):
    for _ in range(30):
        try:
            records=read(folder/'receipts.json');usage=read(folder/'usage_receipt.json')
            if len(records)==usage['completed_videos'] and sum(r['samples'] for r in records.values())==usage['completed_cached_frames']:return records,usage
        except (OSError,json.JSONDecodeError):pass
        time.sleep(.1)
    raise RuntimeError('No coherent snapshot;do not restart extraction')


def main(cache_id,partial=False):
    folder=HERE/'feature_sets'/cache_id;protocol=read(folder/'protocol.json');records,usage=stable(folder);assert records
    target=folder/(f'independent_cache_validation_partial_{len(records):02d}.json' if partial else 'independent_cache_validation.json');assert not target.exists()
    source=HERE/'feature_sets'/protocol['source_feature_set'];old=read(source/'receipts.json');old_protocol=read(source/'protocol.json');items={i['id']:i for i in protocol['inputs']}
    assert protocol['inputs']==old_protocol['inputs'] and len(items)==32 and set(records)<=set(items)
    assert sha(HERE/'dino_letterbox_features.py')==protocol['execution_source_sha256'] and all(sha(HERE/n)==v for n,v in protocol['dependencies'].items())
    assert all(sha(source/n)==v for n,v in protocol['source_hashes'].items())
    assert protocol['weight']==old_protocol['weight'] and sha(Path(protocol['weight']['local_path']))==protocol['weight']['sha256']=='d73036b56966966d07975d696bde331762f37297e2f095de8cea0040c3aa0841'
    assert protocol['repository']=='facebook/dinov2-base' and protocol['thinking_level'] is None and protocol['device']=='cpu' and protocol['inference_dtype']=='float32' and protocol['sample_fps']==2 and protocol['batch_size']==16
    assert protocol['processor_base']==old_protocol['processor'] and protocol['preprocessing']['processor_call_kwargs']==dict(do_resize=False,do_center_crop=False)
    control=read(folder/'original_crop_control.json');assert control['status']=='passed' and control['frames']==16 and control['maximum_global_error']<1e-4
    rows=[];maximum_pixel=maximum_tile=maximum_mean=0.
    for vid,r in records.items():
        path=ROOT/r['source'];check=ROOT/r['sample_check'];assert path.resolve()==(folder/'features'/(vid+'.npz')).resolve() and check.resolve()==(folder/'checks'/(vid+'.npz')).resolve()
        assert sha(path)==r['sha256'] and sha(check)==r['sample_check_sha256'] and sha(ROOT/old[vid]['source'])==r['source_crop_cache_sha256']==old[vid]['sha256']
        assert r['original_video_sha256']==items[vid]['video_sha256'] and r['weight_sha256']==protocol['weight']['sha256'] and r['model']==protocol['repository'] and r['thinking_level'] is None and r['paid_api_calls']==0
        with np.load(path) as f:times=f['times'];tiles=f['dino_tiles'];mean=f['dino_mean']
        with np.load(ROOT/old[vid]['source']) as f:old_times=f['times'];old_mean=f['dino_mean']
        n=r['samples'];assert tiles.shape==(n,16,768) and mean.shape==(n,768) and np.array_equal(times,np.arange(n)/2) and np.array_equal(times,old_times)
        assert tiles.dtype==np.float16 and mean.dtype==np.float32 and np.isfinite(tiles).all() and np.isfinite(mean).all()
        assert np.max(abs(np.linalg.norm(tiles.astype(np.float32),axis=-1)-1))<.001 and np.max(abs(np.linalg.norm(mean,axis=-1)-1))<2e-5 and r['batches']==math.ceil(n/16)
        difference=float(np.max(abs(mean-old_mean)));assert difference==r['maximum_global_difference_from_crop']
        with np.load(check) as f:original=f['original_rgb'];boxed=f['letterbox_rgb'];pixel=f['pixel_values'];tokens=f['patch_tokens']
        assert original.dtype==boxed.dtype==np.uint8 and boxed.shape==(224,224,3) and pixel.shape==(3,224,224) and tokens.shape==(256,768)
        height,width=original.shape[:2];scale=224/max(height,width);rh=max(1,int(round(height*scale)));rw=max(1,int(round(width*scale)));top=(224-rh)//2;left=(224-rw)//2
        geometry=r['geometry'];assert (geometry['input_width'],geometry['input_height'],geometry['resized_width'],geometry['resized_height'],geometry['left'],geometry['top'])==(width,height,rw,rh,left,top)
        expected=np.empty((224,224,3),np.uint8);expected[:]=[124,116,104];expected[top:top+rh,left:left+rw]=np.asarray(Image.fromarray(original).resize((rw,rh),Image.Resampling.BICUBIC));np.testing.assert_array_equal(boxed,expected)
        cfg=protocol['processor_base'];expected=((boxed.astype(np.float64)/255-np.asarray(cfg['image_mean']))/np.asarray(cfg['image_std'])).transpose(2,0,1)
        error=float(np.max(abs(pixel-expected)));assert error<2e-6;maximum_pixel=max(maximum_pixel,error)
        patches=tokens.astype(np.float64).reshape(16,16,768);local=[]
        for y in range(4):
            for x in range(4):
                block=patches[y*4:(y+1)*4,x*4:(x+1)*4];v=np.add.reduce(np.add.reduce(block,axis=0),axis=0)/16;local.append(v/max(np.sqrt(np.dot(v,v)),1e-12))
        error=float(np.max(abs(np.asarray(local)-tiles[0].astype(np.float64))));assert error<.001;maximum_tile=max(maximum_tile,error)
        v=np.add.reduce(tokens.astype(np.float64),axis=0)/256;v/=max(np.sqrt(np.dot(v,v)),1e-12);error=float(np.max(abs(v-mean[0])));assert error<2e-6;maximum_mean=max(maximum_mean,error)
        if not partial:assert sha(ROOT/items[vid]['video'])==items[vid]['video_sha256']
        rows.append(dict(video_id=vid,samples=n,batches=r['batches'],cache_sha256=r['sha256'],sample_sha256=r['sample_check_sha256'],maximum_global_difference_from_crop=difference))
    assert usage['new_letterbox_image_frames']>=sum(r['samples'] for r in records.values()) and usage['original_crop_control_image_frames']==16 and usage['paid_api_calls']==0
    if not partial:
        validation=read(folder/'validation.json');assert validation['status']=='passed' and usage['status']=='complete' and set(records)==set(items)
        assert usage['new_letterbox_image_frames']==17762 and usage['completed_cached_frames']==17762 and usage['total_successful_image_frames']==17778 and usage['attempted_image_frames']==17778 and usage['decoded_frames']==17762 and usage['batch_forward_calls']==1125
    result=dict(status='partial_cache_checks_passed_not_full_completion' if partial else 'passed',created_utc=datetime.now(timezone.utc).isoformat(),videos_checked=len(rows),expected_videos=32,receipt_snapshot=records,usage_snapshot=usage,checks=rows,maximum_sample_pixel_error=maximum_pixel,maximum_sample_serialized_tile_error=maximum_tile,maximum_sample_global_pool_error=maximum_mean,source_protocol_sha256=sha(folder/'protocol.json'),original_crop_control_sha256=sha(folder/'original_crop_control.json'),verifier_sha256=sha(Path(__file__)),scope='All saved cache bytes,time grids,norms,usage and frozen provenance;one saved decoded/letterboxed/pixel/patch sample per completed video independently transformed and pooled. Full mode hashes original videos. No encoder rerun,no full-video independent decoding,semantic/human review or detector accuracy.',new_model_forwards_in_verifier=0,paid_calls=0)
    dump(target,result);print(json.dumps({k:v for k,v in result.items() if k in ['status','videos_checked','maximum_sample_pixel_error','maximum_sample_serialized_tile_error','maximum_sample_global_pool_error']}),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('cache_id');p.add_argument('--partial',action='store_true');a=p.parse_args();main(a.cache_id,a.partial)
