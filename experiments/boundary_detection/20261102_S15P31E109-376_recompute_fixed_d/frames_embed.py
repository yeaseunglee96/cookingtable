"""영상·클립 → 369 run_luna.py와 같은 1fps 640px 프레임 → 375 embed.py와 같은 CLIP B/16 임베딩. 프레임을 뽑은 원본 영상은 지운다(CC BY-NC)."""
import json, pathlib, subprocess, sys, time
import numpy as np, torch, open_clip
from PIL import Image
FF = r"C:/Users/SSAFY/.venvs/robotable-ml/Lib/site-packages/imageio_ffmpeg/binaries/ffmpeg-win-x86_64-v7.1.exe"
ROOT = pathlib.Path(r"C:/Users/SSAFY/Desktop/robotable_hj_workspace/shared-data/ek100")
WORK = ROOT / "local-data/ek100_work"
srcs = {p.stem: p for p in (WORK / "videos").glob("*.MP4")}
srcs.update({p.stem: p for p in (ROOT / "local-data/ek100_stable/clips").glob("*.mp4")})
want = sys.argv[1].split(",") if len(sys.argv) > 1 else sorted(srcs)
tag = "ViT-B-16_laion2b_s34b_b88k"; eo = WORK / "emb" / tag; eo.mkdir(parents=True, exist_ok=True)
m = pre = None
for v in want:
    fo = WORK / "frames_1fps_640" / v; done = fo / "_done.json"
    if not done.exists():
        if v not in srcs: print("no source", v); continue
        fo.mkdir(parents=True, exist_ok=True)
        subprocess.run([FF, "-hide_banner", "-loglevel", "error", "-i", str(srcs[v]), "-vf", "fps=1:round=near,scale=640:-2", "-q:v", "4",
                        "-start_number", "0", "-y", str(fo / "%05d.jpg")], check=True)
        done.write_text(json.dumps({"frames": len(list(fo.glob("*.jpg"))), "src": srcs[v].name}))
    if v in srcs and srcs[v].suffix == ".MP4":
        srcs[v].unlink()  # 프레임을 뽑았으니 원본 영상은 지운다
    if (eo / f"{v}.npy").exists(): continue
    if m is None:
        m, _, pre = open_clip.create_model_and_transforms("ViT-B-16", pretrained="laion2b_s34b_b88k", device="cuda"); m.eval()
    files = sorted(fo.glob("*.jpg")); feats = []
    with torch.no_grad(), torch.autocast("cuda"):
        for i in range(0, len(files), 64):
            x = torch.stack([pre(Image.open(f).convert("RGB")) for f in files[i:i + 64]]).cuda()
            feats.append(torch.nn.functional.normalize(m.encode_image(x).float(), dim=-1).cpu().numpy())
    np.save(eo / f"{v}.npy", np.concatenate(feats).astype(np.float32))
    print(time.strftime("%H:%M:%S"), v, len(files), "frames", flush=True)
print("done", flush=True)
