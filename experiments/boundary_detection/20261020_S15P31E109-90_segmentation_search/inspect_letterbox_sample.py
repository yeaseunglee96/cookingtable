"""Visualize the first saved input sample;no new decoding or encoder inference."""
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


def main(cache_id):
    os.environ['HF_HUB_OFFLINE']='1';os.environ['TRANSFORMERS_OFFLINE']='1'
    from transformers import AutoImageProcessor
    folder=HERE/'feature_sets'/cache_id;protocol=json.loads((folder/'protocol.json').read_text());records=json.loads((folder/'receipts.json').read_text());vid=protocol['inputs'][0]['id'];record=records[vid]
    audit=folder/'independent_cache_validation_partial_01.json';assert json.loads(audit.read_text())['status']=='partial_cache_checks_passed_not_full_completion'
    path=ROOT/record['sample_check'];assert sha(path)==record['sample_check_sha256']
    with np.load(path) as f:original=f['original_rgb'];boxed=f['letterbox_rgb'];new_pixel=f['pixel_values']
    processor=AutoImageProcessor.from_pretrained(str(Path(protocol['weight']['local_path']).parent),local_files_only=True);assert processor_matches(processor.to_dict(),protocol['processor_base'])
    old_pixel=processor(images=[Image.fromarray(original)],return_tensors='np')['pixel_values'][0]
    old_rgb=np.rint(np.clip((old_pixel.transpose(1,2,0)*np.asarray(protocol['processor_base']['image_std'])+np.asarray(protocol['processor_base']['image_mean']))*255,0,255)).astype(np.uint8)
    assert old_rgb.shape==boxed.shape==(224,224,3) and not np.array_equal(old_pixel,new_pixel)
    out=HERE/'diagnostics'/('20261020_letterbox_first_sample_'+cache_id.split('_')[-1]);out.mkdir(exist_ok=False)
    plt.rcParams.update({'svg.fonttype':'none','svg.hashsalt':'S15P31E109-90-letterbox-sample'})
    fig,axes=plt.subplots(1,3,figsize=(12,4),layout='constrained')
    for ax,pixels,title in zip(axes,[original,old_rgb,boxed],['Decoded original frame','Existing default DINO crop','New full-frame letterbox']):ax.imshow(pixels);ax.set_title(title);ax.set_axis_off()
    fig.suptitle(f'{vid} / first decoded2fps frame / preprocessing only');fig.savefig(out/'comparison.svg');fig.savefig(out/'comparison.png',dpi=130);plt.close(fig)
    dump(out/'receipt.json',dict(status='first_sample_visualization_generated_agent_review_pending',video_id=vid,source_protocol_sha256=sha(folder/'protocol.json'),source_sample_sha256=sha(path),source_partial_audit_sha256=sha(audit),figure_sha256=sha(out/'comparison.svg'),old_preprocessing_tensor_differs_from_new=True,generator_sha256=sha(Path(__file__)),scope='One saved first-frame sample. Old RGB reconstructed for display from official processor pixel_values. No additional decoder or encoder calls,not representative event coverage or detector performance.',new_model_forwards=0,new_decoded_frames=0,paid_calls=0))
    print(json.dumps(dict(video_id=vid,figure=str(out/'comparison.png'))),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('cache_id');main(p.parse_args().cache_id)
