"""Score frozen video features with a final S1 ensemble; no labels are read."""
import argparse
from pathlib import Path
import numpy as np
import torch
from train_v2 import Head,feature_inputs,order_frames


def main(args):
    device='cuda' if torch.cuda.is_available() else 'cpu'
    payload=torch.load(args.checkpoint,map_location='cpu',weights_only=True)
    with np.load(args.features) as data:
        times=data['times'].copy();diff=data['diff'].copy();vector=data['vector'].copy()
    if payload['encoder']=='facebook/dinov2-base':
        if not args.dino_features:raise ValueError('--dino-features required for the larger encoder recipe')
        with np.load(args.dino_features) as dino:
            assert np.allclose(times,dino['times']);vector=dino['dino_mean'].copy()
    x=feature_inputs(vector,diff)[0][payload['feature_key']]
    mean=payload['mean'].numpy();std=payload['std'].numpy()
    tensor=torch.from_numpy(np.clip((x-mean)/std,-10,10).T.copy()).unsqueeze(0).to(device)
    values=[]
    with torch.inference_mode():
        for state in payload['states']:
            model=Head(payload['input_dim'],payload['temporal']).to(device).eval();model.load_state_dict(state)
            values.append(torch.sigmoid(model(tensor))[0].cpu().numpy())
    score=np.mean(values,axis=0);count=min(len(times),args.unique_frames)
    selected=np.sort(order_frames(score)[:count])
    target=Path(args.output)
    if target.exists():raise RuntimeError('Output exists')
    np.savez_compressed(target,s1_scores=score,times=times,selected_times=times[selected])
    print(f'Saved {len(score)} dense scores and {count} unique selected frames to {target}')


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--checkpoint',required=True);p.add_argument('--features',required=True);p.add_argument('--dino-features')
    p.add_argument('--unique-frames',type=int,required=True);p.add_argument('--output',required=True);main(p.parse_args())
