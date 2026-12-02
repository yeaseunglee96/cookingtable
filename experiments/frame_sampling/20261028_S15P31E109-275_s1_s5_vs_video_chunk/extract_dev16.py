"""사람 검수 16편에 !167과 같은 입력 특징을 만든다. 모델 API 호출 없음.
- 임베딩·차이: -128 extract_features.py의 decode/spatial_difference/모델 구성을 그대로 복제 (MobileNetV3-small, 가중치 SHA 047dcff4…)
- 움직임: !167 extract_motion.py의 decode/features를 import (crop = 원본 전체 프레임)
출력: cache/dev16_feat/<video_id>.npz (Git 제외)
"""
import json, re, subprocess, time
import cv2, imageio_ffmpeg, numpy as np, torch  # cv2를 torch보다 먼저 import (computer_vision 환경 DLL 충돌)
from torch import nn
from torchvision.models import mobilenet_v3_small
import paths
paths.m167()
import extract_motion as em
WEIGHTS_URL = 'https://download.pytorch.org/models/mobilenet_v3_small-047dcff4.pth'
FILTER = "setpts=PTS-STARTPTS,select='isnan(prev_selected_t)+gte(t,floor(prev_selected_t)+1)',scale=224:224:force_original_aspect_ratio=decrease,pad=224:224:(ow-iw)/2:(oh-ih)/2,showinfo"
OUT = paths.FEAT


def spatial_difference(frames):
    small = np.stack([cv2.resize(f, (96, 96), interpolation=cv2.INTER_AREA) for f in frames]).astype(np.float32) / 255
    gray = np.stack([cv2.cvtColor(f, cv2.COLOR_RGB2GRAY) for f in small])
    rgb_delta = np.zeros_like(small); gray_delta = np.zeros_like(gray)
    rgb_delta[1:] = np.abs(small[1:] - small[:-1]); gray_delta[1:] = np.abs(gray[1:] - gray[:-1])
    rgb_tiles = rgb_delta.reshape(len(frames), 3, 32, 3, 32, 3).mean(axis=(2, 4))
    gray_tiles = gray_delta.reshape(len(frames), 3, 32, 3, 32)
    f = np.concatenate([rgb_tiles, gray_tiles.mean(axis=(2, 4))[..., None], gray_tiles.std(axis=(2, 4))[..., None]], axis=-1).reshape(len(frames), 45)
    valid = np.ones(len(frames), bool); valid[0] = False
    return f.astype(np.float32), valid


def decode(media):
    cmd = [imageio_ffmpeg.get_ffmpeg_exe(), '-hide_banner', '-nostdin', '-threads', '2', '-i', str(media), '-an', '-vf', FILTER,
           '-vsync', '0', '-f', 'rawvideo', '-pix_fmt', 'rgb24', 'pipe:1']
    r = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
    log = r.stderr.decode('utf-8', errors='replace')
    frames = np.frombuffer(r.stdout, np.uint8).reshape(-1, 224, 224, 3)
    times = np.array([float(t) for t in re.findall(r'\bn:\s*\d+\s+pts:\s*-?\d+\s+pts_time:([\d.eE+\-]+)', log)])
    assert len(times) == len(frames) > 0
    return frames, times


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    torch.backends.cuda.matmul.allow_tf32 = False; torch.backends.cudnn.allow_tf32 = False; torch.manual_seed(0)
    m = mobilenet_v3_small(weights=None)
    m.load_state_dict(torch.hub.load_state_dict_from_url(WEIGHTS_URL, model_dir=str(paths.CACHE), map_location='cpu', check_hash=True))
    m = nn.Sequential(m.features, nn.AdaptiveAvgPool2d(1), nn.Flatten(1)).to('cuda').eval().requires_grad_(False)
    mean = torch.tensor([.485, .456, .406], device='cuda')[None, :, None, None]
    std = torch.tensor([.229, .224, .225], device='cuda')[None, :, None, None]
    for v in json.loads(paths.VIDEOS.read_text('utf-8')):
        out = OUT / f"{v['video_id']}.npz"
        if out.exists():
            continue
        t0 = time.perf_counter()
        src = paths.DATA_ROOT / v['path']
        frames, times = decode(src)
        embs = []
        with torch.no_grad():
            for i in range(0, len(frames), 64):
                x = torch.from_numpy(frames[i:i + 64]).to('cuda').permute(0, 3, 1, 2).float() / 255
                embs.append(m((x - mean) / std).cpu().numpy())
        emb = np.concatenate(embs).astype(np.float32)
        dif, dv = spatial_difference(frames)
        cap = cv2.VideoCapture(str(src)); w, h = int(cap.get(3)), int(cap.get(4)); cap.release()
        mframes = em.decode(src, (0, 0, w, h))
        mx, mnames = em.features(mframes, len(times))
        np.savez_compressed(out, timestamps_s=times, embedding=emb, difference=dif, embedding_valid=np.ones(len(times), bool),
                            difference_valid=dv, motion=mx, motion_decoded_frames=len(mframes), wh=np.array([w, h]))
        print(v['video_id'], len(times), 's', f'{w}x{h}', f'{time.perf_counter() - t0:.1f}s', flush=True)


if __name__ == '__main__':
    main()
