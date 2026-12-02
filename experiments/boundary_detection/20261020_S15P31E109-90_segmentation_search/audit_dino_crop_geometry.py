"""Nominal inherited DINO crop footprint;no pixels,decoder,encoder or labels."""
import csv
import inspect
import json
from pathlib import Path
import numpy as np
import transformers
from transformers.image_transforms import get_resize_output_image_size
from search import HERE,ROOT,sha,dump,table


def main():
    source=HERE/'feature_sets/20261020_dino_spatial_tiles_2fps_v1';protocol=json.loads((source/'protocol.json').read_text());cfg=protocol['processor']
    assert cfg['do_resize'] and cfg['do_center_crop'] and cfg['size']=={'shortest_edge':256} and cfg['crop_size']=={'height':224,'width':224}
    assert transformers.__version__==protocol['transformers']=='5.5.0'
    manifest=ROOT/'Dataset/manifest.csv'
    with manifest.open(encoding='utf-8-sig',newline='') as stream:by_sha={r['oid'].split(':')[-1]:r for r in csv.DictReader(stream)}
    out=HERE/'diagnostics/20261020_dino_crop_geometry_v1';out.mkdir(exist_ok=False);rows=[]
    for item in protocol['inputs']:
        record=by_sha[item['video_sha256']];width=int(record['width']);height=int(record['height']);dw=320;dh=round(height/width*dw/2)*2
        rh,rw=get_resize_output_image_size(np.empty((dh,dw,3),np.uint8),256,default_to_square=False,input_data_format='channels_last');left=(rw-224)//2;top=(rh-224)//2
        rows.append(dict(video_id=item['id'],original_width=width,original_height=height,decoder_width=dw,decoder_height=dh,processor_resized_width=rw,processor_resized_height=rh,full_crop_x0=left/rw,full_crop_y0=top/rh,full_crop_x1=(left+224)/rw,full_crop_y1=(top+224)/rh,retained_width_fraction=224/rw,retained_height_fraction=224/rh,retained_nominal_area_fraction=224*224/(rw*rh),center4_nominal_area_fraction=112*112/(rw*rh)))
    assert len(rows)==32 and len({r['video_id'] for r in rows})==32
    table(out/'per_video.csv',rows)
    dump(out/'receipt.json',dict(status='nominal_crop_geometry_audit_complete',videos=32,minimum_retained_nominal_area_fraction=min(r['retained_nominal_area_fraction'] for r in rows),maximum_retained_nominal_area_fraction=max(r['retained_nominal_area_fraction'] for r in rows),portrait_videos=sum(r['original_height']>r['original_width'] for r in rows),processor_config=cfg,source_protocol_sha256=sha(source/'protocol.json'),manifest_sha256=sha(manifest),extractor_source_sha256=sha(HERE/'dino_spatial_features.py'),resize_helper_source_file=inspect.getsourcefile(get_resize_output_image_size),resize_helper_source_file_sha256=sha(inspect.getsourcefile(get_resize_output_image_size)),generator_sha256=sha(Path(__file__)),table_sha256=sha(out/'per_video.csv'),scope='Nominal geometry from cached actual processor config,manifest dimensions and original decoder rounding rule. Current same-version resize helper used on empty arrays;not image-content coverage,object visibility,encoder replay or boundary accuracy. Resampling filter support near crop edges is not modeled. No label fields used.',new_model_forwards=0,new_decoded_frames=0,paid_calls=0))
    print(json.dumps({k:v for k,v in json.loads((out/'receipt.json').read_text()).items() if k in ['videos','minimum_retained_nominal_area_fraction','maximum_retained_nominal_area_fraction','portrait_videos']}),flush=True)


if __name__=='__main__':main()
