"""Approved frozen DINO extraction with complete-frame letterboxing,CPU only."""
import argparse
from datetime import datetime,timezone
import json
import os
from pathlib import Path
import subprocess
import time
import numpy as np
from PIL import Image
from search import HERE,ROOT,base,sha,dump
from dino_spatial_features import spatial_pool


def letterbox(image,side=224,fill=(124,116,104)):
    assert image.mode=='RGB' and side>0
    width,height=image.size;scale=side/max(width,height);rw=max(1,round(width*scale));rh=max(1,round(height*scale));left=(side-rw)//2;top=(side-rh)//2
    output=Image.new('RGB',(side,side),fill);output.paste(image.resize((rw,rh),Image.Resampling.BICUBIC),(left,top))
    return output,dict(input_width=width,input_height=height,resized_width=rw,resized_height=rh,left=left,top=top,side=side,fill_rgb=list(fill),resample='PIL BICUBIC',complete_frame_before_resampling=True)


def processor_matches(actual,expected):
    # to_dict retains tuples;the historical JSON necessarily stores lists.
    return json.loads(json.dumps(actual))==json.loads(json.dumps(expected))


def main(cache_id,retry_of=None):
    os.environ['HF_HUB_OFFLINE']='1';os.environ['TRANSFORMERS_OFFLINE']='1'
    import cv2
    import torch
    import transformers
    from transformers import AutoModel,AutoImageProcessor
    torch.set_num_threads(8);torch.manual_seed(0)
    source=HERE/'feature_sets/20261020_dino_spatial_tiles_2fps_v1';old_protocol=json.loads((source/'protocol.json').read_text());old=json.loads((source/'receipts.json').read_text())
    assert json.loads((source/'independent_cache_validation.json').read_text())['status']=='passed'
    weight=old_protocol['weight'];path=Path(weight['local_path']);assert sha(path)==weight['sha256']=='d73036b56966966d07975d696bde331762f37297e2f095de8cea0040c3aa0841'
    assert weight['snapshot_revision']=='f9e44c814b77203eaa57a6bdbbd535f21ede1415'
    items=old_protocol['inputs'];assert len(items)==32 and set(old)=={i['id'] for i in items}
    assert all((ROOT/i['video']).exists() for i in items)
    previous=None
    if retry_of:
        failed=HERE/'feature_sets'/retry_of;failure=json.loads((failed/'failure.json').read_text());assert failure['status']=='failed_partial_cache_preserved'
        previous=dict(cache_id=retry_of,protocol_sha256=sha(failed/'protocol.json'),failure_sha256=sha(failed/'failure.json'),usage_sha256=sha(failed/'usage_receipt.json'),reason='Explicit failed-attempt continuation after processor JSON tuple/list comparison fix;not an observation timeout restart.')
    out=HERE/'feature_sets'/cache_id;out.mkdir(exist_ok=False);(out/'features').mkdir();(out/'checks').mkdir()
    sources={n:sha(HERE/n) for n in ['dino_spatial_features.py','search.py']};parent_hashes={n:sha(source/n) for n in ['protocol.json','receipts.json','validation.json','independent_cache_validation.json']}
    protocol=dict(created_utc=datetime.now(timezone.utc).isoformat(),authorization='User explicitly approved free local frozen CLIP/DINO feature extraction. No trainable head or paid API.',execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),execution_source_sha256=sha(Path(__file__)),dependencies=sources,source_feature_set=source.name,source_hashes=parent_hashes,repository='facebook/dinov2-base',weight=weight,thinking_level=None,device='cpu',threads=8,seed=0,batch_size=16,sample_fps=2,torch=torch.__version__,transformers=transformers.__version__,inference_dtype='float32',tile_cache_dtype='float16',global_cache_dtype='float32',inputs=items,
        processor_base=old_protocol['processor'],preprocessing=dict(mode='full_frame_letterbox',side=224,fill_rgb=[124,116,104],resample='PIL BICUBIC',geometry='Uniform scale224/max(width,height),nearest integer resized sides,min1;center integer padding. No crop;embedded original bars retained.',processor_call_kwargs=dict(do_resize=False,do_center_crop=False)),
        control='First16 decoded frames of first video also run through original default processor and same model;global means must match published crop cache within1e-4. This is16 additional encoder image forwards,not a new paid call.',
        previous_failed_attempt=previous,scope='Same approved pinned frozen DINO,full-frame preprocessing change only. Offline2fps decoder identical to original extraction. Padding and reduced object scale confound pure coverage effects. No labels,training,semantic labeling or detector performance. Partial and failed outputs preserved.',paid_api_calls=0)
    dump(out/'protocol.json',protocol);receipts={};dump(out/'receipts.json',receipts);started=time.perf_counter();decoded=frames=calls=control_frames=control_calls=attempted=0;current=None
    def usage(status):
        dump(out/'usage_receipt.json',dict(status=status,completed_videos=len(receipts),total_videos=32,in_progress_video=current,completed_cached_frames=sum(r['samples'] for r in receipts.values()),new_letterbox_image_frames=frames,original_crop_control_image_frames=control_frames,total_successful_image_frames=frames+control_frames,batch_forward_calls=calls+control_calls,attempted_image_frames=attempted,decoded_frames=decoded,elapsed_seconds=time.perf_counter()-started,paid_api_calls=0))
    usage('loading_local_weights')
    try:
        processor=AutoImageProcessor.from_pretrained(str(path.parent),local_files_only=True);model=AutoModel.from_pretrained(str(path.parent),local_files_only=True).eval()
        assert processor_matches(processor.to_dict(),protocol['processor_base']) and protocol['processor_base']==old_protocol['processor']
        for item in items:
            current=vid=item['id'];video=ROOT/item['video'];assert sha(video)==item['video_sha256'];record=old[vid];assert sha(ROOT/record['source'])==record['sha256']
            with np.load(ROOT/record['source']) as f:expected_times=f['times'].copy();expected_mean=f['dino_mean'].copy()
            cap=cv2.VideoCapture(str(video));width=320;height=round(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)/cap.get(cv2.CAP_PROP_FRAME_WIDTH)*width/2)*2;cap.release();assert width>0 and height>0
            command=[base.imageio_ffmpeg.get_ffmpeg_exe(),'-v','error','-threads','2','-i',str(video),'-vf','fps=2:start_time=0,scale=320:-2:flags=area','-f','rawvideo','-pix_fmt','rgb24','-']
            decoder=subprocess.Popen(command,stdout=subprocess.PIPE,stderr=subprocess.PIPE);tiles=[];means=[];batch=[];video_batches=0;video_start=time.perf_counter();geometry=None;sample_path=out/'checks'/(vid+'.npz')
            def flush():
                nonlocal frames,calls,control_frames,control_calls,attempted,video_batches,geometry
                if not batch:return
                if not receipts and video_batches==0:
                    assert len(batch)==16;attempted+=len(batch);usage('running_original_crop_control')
                    with torch.inference_mode():old_tokens=model(**processor(images=batch,return_tensors='pt')).last_hidden_state[:,1:,:].float().numpy()
                    _,old_mean=spatial_pool(old_tokens);control_frames+=len(batch);control_calls+=1;error=float(np.max(abs(old_mean-expected_mean[:len(batch)])))
                    dump(out/'original_crop_control.json',dict(status='passed' if error<1e-4 else 'failed',video_id=vid,frames=len(batch),maximum_global_error=error,source_cache_sha256=record['sha256'],actual_dino_image_forwards=len(batch),paid_api_calls=0));assert error<1e-4,('Original crop replay failed',error)
                transformed=[]
                for image in batch:
                    image,g=letterbox(image)
                    if geometry is None:geometry=g
                    assert geometry==g;transformed.append(image)
                inputs=processor(images=transformed,do_resize=False,do_center_crop=False,return_tensors='pt');assert tuple(inputs['pixel_values'].shape)==(len(batch),3,224,224)
                attempted+=len(batch);usage('running_letterbox_inference')
                with torch.inference_mode():tokens=model(**inputs).last_hidden_state[:,1:,:].float().numpy();tile,mean=spatial_pool(tokens)
                assert tokens.shape==(len(batch),256,768) and np.isfinite(tile).all() and np.isfinite(mean).all();frames+=len(batch);calls+=1;video_batches+=1
                if video_batches==1:np.savez_compressed(sample_path,original_rgb=np.asarray(batch[0]),letterbox_rgb=np.asarray(transformed[0]),pixel_values=inputs['pixel_values'][0].cpu().numpy(),patch_tokens=tokens[0])
                tiles.append(tile.astype(np.float16));means.append(mean);batch.clear();usage('extracting_current_video')
                if video_batches%8==0:print(json.dumps(dict(event='letterbox_progress',video_id=vid,completed_videos=len(receipts),letterbox_frames=frames,control_frames=control_frames,total_batches=calls+control_calls,elapsed_seconds=time.perf_counter()-started)),flush=True)
            try:
                while True:
                    buf=decoder.stdout.read(width*height*3)
                    if not buf:break
                    if len(buf)!=width*height*3:raise RuntimeError('Partial decoded frame')
                    decoded+=1;batch.append(Image.fromarray(np.frombuffer(buf,np.uint8).reshape(height,width,3)))
                    if len(batch)==16:flush()
                flush();stderr=decoder.stderr.read();code=decoder.wait();assert code==0,stderr.decode(errors='replace')[-1000:]
            finally:
                if decoder.poll() is None:decoder.kill();decoder.wait()
                decoder.stdout.close();decoder.stderr.close()
            tile=np.concatenate(tiles);mean=np.concatenate(means);times=np.arange(len(mean))/2;assert np.array_equal(times,expected_times) and mean.shape==expected_mean.shape
            norm_error=float(np.max(abs(np.linalg.norm(tile.astype(np.float32),axis=-1)-1)));assert norm_error<.001
            target=out/'features'/(vid+'.npz');np.savez_compressed(target,dino_tiles=tile,dino_mean=mean,times=times)
            receipts[vid]=dict(source=target.relative_to(ROOT).as_posix(),sha256=sha(target),samples=len(times),tile_shape=list(tile.shape),batches=video_batches,elapsed_seconds=time.perf_counter()-video_start,source_crop_cache_sha256=record['sha256'],maximum_global_difference_from_crop=float(np.max(abs(mean-expected_mean))),maximum_tile_unit_norm_error=norm_error,original_video_sha256=item['video_sha256'],geometry=geometry,sample_check=sample_path.relative_to(ROOT).as_posix(),sample_check_sha256=sha(sample_path),model='facebook/dinov2-base',weight_sha256=weight['sha256'],thinking_level=None,paid_api_calls=0)
            dump(out/'receipts.json',receipts);usage('video_cached');print(json.dumps(dict(event='letterbox_video_done',video_id=vid,completed_videos=len(receipts),letterbox_frames=frames,control_frames=control_frames,elapsed_seconds=time.perf_counter()-started)),flush=True)
        current=None;assert frames==decoded==17762 and control_frames==16 and calls==1124 and control_calls==1 and attempted==17778
        assert sha(Path(__file__))==protocol['execution_source_sha256'] and all(sha(HERE/n)==v for n,v in sources.items()) and all(sha(source/n)==v for n,v in parent_hashes.items()) and sha(path)==weight['sha256']
        usage('complete');dump(out/'validation.json',dict(status='passed',videos=32,new_letterbox_image_frames=frames,original_crop_control_image_frames=control_frames,total_successful_image_frames=frames+control_frames,batch_forward_calls=calls+control_calls,decoded_frames=decoded,source_unchanged=True,weight_unchanged=True,paid_api_calls=0,elapsed_seconds=time.perf_counter()-started,scope='Producer checks only;independent serialized/preprocessing/pooling audit and original-video review remain separate. No detector result.'))
    except Exception as error:
        usage('failed_preserve_partial');dump(out/'failure.json',dict(status='failed_partial_cache_preserved',exception_type=type(error).__name__,message=str(error),completed_videos=len(receipts),new_letterbox_image_frames=frames,original_crop_control_image_frames=control_frames,attempted_image_frames=attempted,decoded_frames=decoded,paid_api_calls=0));raise


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--cache-id',required=True);p.add_argument('--retry-of');a=p.parse_args();main(a.cache_id,a.retry_of)
