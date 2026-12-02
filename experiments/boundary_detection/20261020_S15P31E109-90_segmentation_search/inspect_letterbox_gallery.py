"""First three protocol-order saved samples;preprocessing gallery,no inference."""
import argparse
import json
import os
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
from PIL import Image
from search import HERE,ROOT,sha,dump
from dino_letterbox_features import processor_matches


def main(cache_id,audit_name):
    os.environ['HF_HUB_OFFLINE']='1';os.environ['TRANSFORMERS_OFFLINE']='1'
    from transformers import AutoImageProcessor
    folder=HERE/'feature_sets'/cache_id;protocol=json.loads((folder/'protocol.json').read_text());audit=folder/audit_name;checks=json.loads(audit.read_text());assert checks['status']=='partial_cache_checks_passed_not_full_completion';records=checks['receipt_snapshot']
    vids=[i['id'] for i in protocol['inputs'][:3]];assert set(vids)<=set(records)
    processor=AutoImageProcessor.from_pretrained(str(Path(protocol['weight']['local_path']).parent),local_files_only=True);assert processor_matches(processor.to_dict(),protocol['processor_base'])
    out=HERE/'diagnostics/20261020_letterbox_first_three_v1';out.mkdir(exist_ok=False);evidence=[]
    plt.rcParams.update({'svg.fonttype':'none','svg.hashsalt':'S15P31E109-90-letterbox-gallery'})
    fig,axes=plt.subplots(3,3,figsize=(12,10),layout='constrained')
    for row,vid in enumerate(vids):
        record=records[vid];path=ROOT/record['sample_check'];assert sha(path)==record['sample_check_sha256']
        with np.load(path) as f:original=f['original_rgb'];boxed=f['letterbox_rgb'];new_pixel=f['pixel_values']
        old_pixel=processor(images=[Image.fromarray(original)],return_tensors='np')['pixel_values'][0]
        old_rgb=np.rint(np.clip((old_pixel.transpose(1,2,0)*np.asarray(protocol['processor_base']['image_std'])+np.asarray(protocol['processor_base']['image_mean']))*255,0,255)).astype(np.uint8)
        assert not np.array_equal(old_pixel,new_pixel)
        for col,pixels in enumerate([original,old_rgb,boxed]):axes[row,col].imshow(pixels);axes[row,col].set_axis_off()
        axes[row,0].set_title(f'{vid} / {original.shape[1]}x{original.shape[0]} decoded')
        axes[row,1].set_title('Existing default DINO crop224')
        axes[row,2].set_title('Complete-frame letterbox224')
        evidence.append(dict(video_id=vid,source_sample=record['sample_check'],source_sample_sha256=record['sample_check_sha256'],geometry=record['geometry'],old_tensor_differs_from_new=True))
    fig.suptitle('First3 protocol-order samples / preprocessing only / no boundary scores');fig.savefig(out/'comparison.svg');fig.savefig(out/'comparison.png',dpi=120);plt.close(fig)
    dump(out/'receipt.json',dict(status='three_sample_gallery_generated_agent_review_pending',cases=3,source_protocol_sha256=sha(folder/'protocol.json'),source_partial_audit=folder.relative_to(HERE).as_posix()+'/'+audit_name,source_partial_audit_sha256=sha(audit),figure_sha256=sha(out/'comparison.svg'),evidence=evidence,generator_sha256=sha(Path(__file__)),scope='First3 protocol-order saved decoded samples,not label/score selected. Official old processor inputs contrasted with saved new letterbox inputs. No new decoder/encoder calls,not event visibility rates or detector results.',new_model_forwards=0,new_decoded_frames=0,paid_calls=0))
    print(json.dumps(dict(cases=3,figure=str(out/'comparison.png'))),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('cache_id');p.add_argument('audit_name');a=p.parse_args();main(a.cache_id,a.audit_name)
