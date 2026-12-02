"""Local small S1 prototype: raw video -> dense scores -> budgeted observations.

No labels, reference counts, action names or external model calls are read.
"""
import argparse
import json
from pathlib import Path
import subprocess
import time
import cv2
import imageio_ffmpeg
import numpy as np
import torch
from torch import nn
from torchvision.models import mobilenet_v3_small
from extract import descriptors,difference
from train_v2 import Head,feature_inputs,order_frames


def main(args):
    out=Path(args.output)
    if out.exists():raise RuntimeError('Output exists')
    started=time.perf_counter();torch.set_num_threads(4)
    device='cuda' if torch.cuda.is_available() else 'cpu'
    payload=torch.load(args.checkpoint,map_location='cpu',weights_only=True)
    if payload['encoder']!='mobilenet_v3_small':raise ValueError('This raw-video entry point is for the small MobileNet recipe')
    encoder=nn.Sequential(mobilenet_v3_small(weights=None).features,nn.AdaptiveAvgPool2d(1),nn.Flatten(1)).to(device).eval()
    encoder.load_state_dict(torch.load(args.encoder,map_location='cpu',weights_only=True))
    cap=cv2.VideoCapture(args.video);duration=cap.get(cv2.CAP_PROP_FRAME_COUNT)/cap.get(cv2.CAP_PROP_FPS);cap.release()
    if args.duration_s is not None:duration=args.duration_s
    loaded=time.perf_counter()
    command=[imageio_ffmpeg.get_ffmpeg_exe(),'-v','error','-threads','2','-i',args.video,'-an','-vf',
             'fps=2:start_time=0,scale=224:224:force_original_aspect_ratio=decrease,pad=224:224:(ow-iw)/2:(oh-ih)/2',
             '-f','rawvideo','-pix_fmt','rgb24','-']
    proc=subprocess.run(command,capture_output=True)
    if proc.returncode:raise RuntimeError('Video decode failed')
    frames=np.frombuffer(proc.stdout,np.uint8).reshape(-1,224,224,3).copy();decoded=time.perf_counter()
    mean=torch.tensor([.485,.456,.406],device=device)[None,:,None,None];std=torch.tensor([.229,.224,.225],device=device)[None,:,None,None]
    vector=[]
    with torch.inference_mode():
        for start in range(0,len(frames),32):
            x=torch.as_tensor(frames[start:start+32],device=device).permute(0,3,1,2).float()/255
            vector.append(encoder((x-mean)/std).cpu().numpy())
    g,t,h=descriptors(frames);diff=difference(g,t,h);inputs=feature_inputs(np.concatenate(vector),diff)[0][payload['feature_key']]
    encoded=time.perf_counter()
    tensor=torch.from_numpy(np.clip((inputs-payload['mean'].numpy())/payload['std'].numpy(),-10,10).T.copy()).unsqueeze(0).to(device)
    scores=[]
    with torch.inference_mode():
        for state in payload['states']:
            head=Head(payload['input_dim'],payload['temporal']).to(device).eval();head.load_state_dict(state)
            scores.append(torch.sigmoid(head(tensor))[0].cpu().numpy())
    score=np.mean(scores,axis=0);times=np.arange(len(score))/2
    count=min(len(score),max(2,int(np.floor(duration*args.budget_fps))))
    selected=np.sort(order_frames(score)[:count]);finished=time.perf_counter()
    data=dict(status='completed',device=device,sample_fps=2,duration_s=duration,duration_source='explicit' if args.duration_s is not None else 'OpenCV nominal frame_count/fps estimate',
              budget_fps_equivalent=args.budget_fps,unique_selected_frames=count,sample_times_s=times.tolist(),s1_scores=score.tolist(),selected_times_s=times[selected].tolist(),
              timing_s=dict(model_load=loaded-started,decode_and_pipe=decoded-loaded,encoder_and_descriptors=encoded-decoded,heads_and_selection=finished-encoded,total=finished-started),
              scope='Offline VOD S1 only. Duration can be supplied for a variable-frame-rate video. Includes no upload, API, action recognition, final segmentation or production P95 measurement.',paid_model_calls=0)
    out.parent.mkdir(parents=True,exist_ok=True);out.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(dict(status='completed',samples=len(score),selected=count,total_s=data['timing_s']['total'])),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--video',required=True);p.add_argument('--checkpoint',required=True);p.add_argument('--encoder',required=True)
    p.add_argument('--budget-fps',type=float,default=.25);p.add_argument('--duration-s',type=float);p.add_argument('--output',required=True);main(p.parse_args())
