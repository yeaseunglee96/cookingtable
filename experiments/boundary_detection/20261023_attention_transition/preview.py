"""Illustrative TRAIN-only attention preview, separate from benchmark results."""
import json
import numpy as np
import torch
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from PIL import Image
from attention import load_internvideo
from extract import H,DATA,clip_frames,native_frames,dump,sha

def main():
    torch.set_num_threads(4);torch.backends.cuda.matmul.allow_tf32=False;torch.backends.cudnn.allow_tf32=False
    out=H/'preview';out.mkdir(exist_ok=True)
    ds=json.loads((DATA/'data/dataset.json').read_text(encoding='utf-8'));v=ds['videos'][0];assert v['split']=='train'
    cid=v['id'];file=H/'features/gemma'/(cid+'.npz')
    with np.load(file) as z:times=z['timestamps'].copy();gemma=z['attention_graph'].copy()
    frames=clip_frames(DATA/v['media_path']);model,probe,encode=load_internvideo();graphs=[]
    with torch.inference_mode():
        for start in range(0,len(times),4):
            batch=np.stack([frames[np.clip(np.arange(round(float(t)*4)-8,round(float(t)*4)+8),0,len(frames)-1)] for t in times[start:start+4]])
            probe.begin();encode(batch);g,s=probe.arrays();graphs.extend(g)
    ivn=np.stack(graphs);anchor=v['boundary_times_s'][0];idx=int(np.abs(times-anchor).argmin());t=float(times[idx])
    stream=native_frames(DATA/v['media_path'],out/'decode.log')
    try:
        for j,frame in enumerate(stream):
            if j==idx:break
    finally:stream.close()
    views=[np.asarray(frame),frames[min(round(t*4),len(frames)-1)]]
    fig,axs=plt.subplots(2,3,figsize=(13,7.8))
    for row,(name,graph,image) in enumerate([('Gemma vision layer 16',gemma[idx].reshape(3,16,17)[-1],views[0]),('InternVideo backbone layer 24',ivn[idx].reshape(3,16,65)[-1],views[1])]):
        mass=graph[:,:16].mean(0).reshape(4,4) if row==0 else graph[:,:64].mean(0).reshape(4,4,4).sum(0)
        axs[row,0].imshow(image);axs[row,0].set_title(f'{name}: input view, {t:.3f}s');axs[row,0].axis('off')
        axs[row,1].imshow(image);heat=np.asarray(Image.fromarray(mass).resize((image.shape[1],image.shape[0]),Image.Resampling.BILINEAR))
        axs[row,1].imshow(heat,cmap='magma',alpha=.55);axs[row,1].set_title('Incoming mass from 16 spatial queries');axs[row,1].axis('off')
        if row==0:
            im=axs[row,2].imshow(graph[:,:16],cmap='magma',aspect='auto');fig.colorbar(im,ax=axs[row,2],shrink=.75)
            axs[row,2].set_xlabel('4x4 key region');axs[row,2].set_ylabel('4x4 query location');axs[row,2].set_title('Head-averaged attention graph')
        else:
            mass_t=graph[:,:64].mean(0).reshape(4,16).sum(1)
            axs[row,2].bar([-1.625,-.625,.375,1.375],mass_t,width=.8,color='#6d458b');axs[row,2].set_xlabel('Key time offset from window center (s)');axs[row,2].set_ylabel('Attention mass');axs[row,2].set_title('Temporal mass; 16 frames / 4 seconds')
    fig.suptitle('TRAIN illustration: sampled attention, not object labels or causal attribution',fontsize=12)
    fig.tight_layout();fig.savefig(out/'attention_comparison.png',dpi=150);plt.close(fig)
    fig,axs=plt.subplots(2,1,figsize=(12,5.5),sharex=True)
    for ax,name,g in zip(axs,['Gemma','InternVideo'],[gemma,ivn]):
        change=np.r_[0,np.linalg.norm(np.diff(g,axis=0),axis=1)];ax.plot(times,change,lw=1.4,label='Attention graph change (L2)')
        for b in v['boundary_times_s']:ax.axvline(b,color='#af552b',ls='--',alpha=.65,lw=1)
        ax.set_ylabel(name+'\ngraph change');ax.grid(alpha=.12);ax.legend(fontsize=8)
    axs[0].set_title('Illustration only: dashed lines are unreviewed AI reference boundaries; model scales differ')
    axs[-1].set_xlabel('Clip time (seconds)');fig.tight_layout();fig.savefig(out/'attention_trajectory.png',dpi=150);plt.close(fig)
    np.savez_compressed(out/'attention_numeric.npz',timestamps=times,gemma_graph=gemma,internvideo_graph=ivn)
    dump(out/'receipt.json',dict(status='illustration_only_not_benchmark',split='train',clip=cid,anchor_s=t,reference_status='unreviewed_ai_only',source_sha256=sha(__file__),gemma_features_sha256=sha(file),internvideo_model_revision='b14495944fe821fbc2fbdd7f01404508ba0d5a6f',frames=len(times),paid_calls=0))
    print('PREVIEW_COMPLETE',flush=True)

if __name__=='__main__':main()
