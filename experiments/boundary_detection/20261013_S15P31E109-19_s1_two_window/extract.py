"""2fps 특징 추출: gray diff, HS/V 히스토그램, DINOv2(CLS/mean/ROI), CLIP 이미지 임베딩."""
import sys, subprocess, time
import numpy as np, cv2, torch, imageio_ffmpeg
from pathlib import Path

VID = Path(sys.argv[1]); OUT = Path(sys.argv[2]); FPS = 2
import os
LAND = os.environ.get('ORIENT') == 'landscape'
W, H = (392, 224) if LAND else (224, 392)  # 세로 720x1280 / 가로 640x352
dev = 'cuda'
from transformers import AutoModel
import open_clip
dino = AutoModel.from_pretrained('facebook/dinov2-base').to(dev).half().eval()
clip, _, _ = open_clip.create_model_and_transforms('ViT-B-16', pretrained='laion2b_s34b_b88k')
clip = clip.to(dev).half().eval()
MEAN_D = torch.tensor([0.485, 0.456, 0.406], device=dev).view(1, 3, 1, 1)
STD_D = torch.tensor([0.229, 0.224, 0.225], device=dev).view(1, 3, 1, 1)
MEAN_C = torch.tensor([0.48145466, 0.4578275, 0.40821073], device=dev).view(1, 3, 1, 1)
STD_C = torch.tensor([0.26862954, 0.26130258, 0.27577711], device=dev).view(1, 3, 1, 1)
# 웍 영역(세로 영상의 중하단) 패치 ROI: 28x16 패치 격자 중 행 11~24, 열 0~14
GR, GC = H // 14, W // 14
roi = torch.zeros(GR, GC, dtype=torch.bool)
if LAND: roi[2:14, 4:24] = True  # 수직 탑뷰 팬: 화면 중앙
else: roi[11:25, 0:15] = True
roi = roi.flatten().to(dev)

cmd = [imageio_ffmpeg.get_ffmpeg_exe(), '-v', 'error', '-hwaccel', 'cuda', '-i', str(VID),
       '-vf', f'fps={FPS},scale={W}:{H}:flags=area', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-']
p = subprocess.Popen(cmd, stdout=subprocess.PIPE, bufsize=10**8)
fs = W * H * 3
gd, hs, vh, cls_, mean_, roi_, clp = [], [], [], [], [], [], []
prev = None; batch = []; t0 = time.time()

@torch.no_grad()
def flush(batch):
    x = torch.from_numpy(np.stack(batch)).to(dev).permute(0, 3, 1, 2).half() / 255
    o = dino(pixel_values=((x - MEAN_D) / STD_D).half()).last_hidden_state
    pt = o[:, 1:]
    cls_.append(o[:, 0].float().cpu().numpy().astype(np.float16))
    mean_.append(pt.mean(1).float().cpu().numpy().astype(np.float16))
    roi_.append(pt[:, roi].mean(1).float().cpu().numpy().astype(np.float16))
    xc = torch.nn.functional.interpolate(x, size=(224, 224), mode='bilinear', antialias=True)
    e = clip.encode_image(((xc - MEAN_C) / STD_C).half())
    clp.append(torch.nn.functional.normalize(e.float(), dim=-1).cpu().numpy().astype(np.float16))

n = 0
while True:
    buf = p.stdout.read(fs)
    if len(buf) < fs: break
    f = np.frombuffer(buf, np.uint8).reshape(H, W, 3)
    g = cv2.GaussianBlur(cv2.cvtColor(f, cv2.COLOR_RGB2GRAY), (5, 5), 0).astype(np.float32)
    gd.append(0.0 if prev is None else float(np.abs(g - prev).mean() / 255)); prev = g
    hsv = cv2.cvtColor(f, cv2.COLOR_RGB2HSV)
    h1 = cv2.calcHist([hsv], [0, 1], None, [24, 16], [0, 180, 0, 256]).flatten(); hs.append(h1 / h1.sum())
    h2 = cv2.calcHist([hsv], [2], None, [16], [0, 256]).flatten(); vh.append(h2 / h2.sum())
    batch.append(f); n += 1
    if len(batch) == 128: flush(batch); batch = []
    if n % 2000 == 0: print(VID.stem, n, f'{time.time()-t0:.0f}s', flush=True)
if batch: flush(batch)
p.wait()
np.savez_compressed(OUT, t=np.arange(n) / FPS, gray_diff=np.array(gd, np.float32),
                    hs=np.array(hs, np.float16), v=np.array(vh, np.float16),
                    dino_cls=np.concatenate(cls_), dino_mean=np.concatenate(mean_),
                    dino_roi=np.concatenate(roi_), clip=np.concatenate(clp))
print('done', VID.stem, n, f'{time.time()-t0:.0f}s')
