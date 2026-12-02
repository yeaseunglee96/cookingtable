"""Render cached preview arrays; no model calls."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import json
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from PIL import Image
from extract import H,DATA,clip_frames,native_frames

out=H/'preview';r=json.loads((out/'receipt.json').read_text());v=json.loads((DATA/'data/dataset.json').read_text(encoding='utf-8'))['videos'][0]
with np.load(out/'attention_numeric.npz') as z:times=z['timestamps'];gemma=z['gemma_graph'];ivn=z['internvideo_graph']
idx=int(np.abs(times-r['anchor_s']).argmin());t=float(times[idx]);stream=native_frames(DATA/v['media_path'],out/'render-decode.log')
try:
    for j,frame in enumerate(stream):
        if j==idx:break
finally:stream.close()
frames=clip_frames(DATA/v['media_path']);views=[np.asarray(frame),frames[min(round(t*4),len(frames)-1)]]
plt.rcParams.update({'axes.titlesize':11,'axes.labelsize':10})
fig,axs=plt.subplots(2,3,figsize=(13,7.8))
for row,(name,graph,image) in enumerate([('Gemma: vision layer 16',gemma[idx].reshape(3,16,17)[-1],views[0]),('InternVideo: layer 24',ivn[idx].reshape(3,16,65)[-1],views[1])]):
    mass=graph[:,:16].mean(0).reshape(4,4) if row==0 else graph[:,:64].mean(0).reshape(4,4,4).sum(0)
    axs[row,0].imshow(image);axs[row,0].set_title(f'{name} | input at {t:.3f}s');axs[row,0].axis('off')
    axs[row,1].imshow(image);heat=np.asarray(Image.fromarray(mass).resize((image.shape[1],image.shape[0]),Image.Resampling.BILINEAR))
    axs[row,1].imshow(heat,cmap='magma',alpha=.55);axs[row,1].set_title('Incoming mass from 16 spatial queries');axs[row,1].axis('off')
    if row==0:
        im=axs[row,2].imshow(graph[:,:16],cmap='magma',aspect='auto');fig.colorbar(im,ax=axs[row,2],shrink=.75)
        axs[row,2].set_xlabel('4x4 key region');axs[row,2].set_ylabel('4x4 query location');axs[row,2].set_title('Head-averaged attention graph')
    else:
        mass_t=graph[:,:64].mean(0).reshape(4,16).sum(1)
        axs[row,2].bar([-1.625,-.625,.375,1.375],mass_t,width=.8,color='#6d458b');axs[row,2].set_xlabel('Key time offset from window center (s)');axs[row,2].set_ylabel('Attention mass');axs[row,2].set_title('Temporal mass: 16 frames / 4 seconds')
fig.suptitle('TRAIN illustration: sampled attention, not object labels or causal attribution',fontsize=12)
fig.tight_layout();fig.savefig(out/'attention_comparison.png',dpi=150);plt.close(fig)
print('RENDER_COMPLETE')
