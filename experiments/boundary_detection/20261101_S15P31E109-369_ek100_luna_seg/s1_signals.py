"""S15P31E109-369: 토큰 0 기준선. 1fps 프레임 CLIP 임베딩의 변화 점수로 경계를 고른다(모델 API 호출 없음, 로컬 GPU).

점수: 초 t-0.5 경계 = 앞 w초 평균 임베딩과 뒤 w초 평균 임베딩의 코사인 거리(w=1,2). 봉우리를 2초 간격 억제로 고르고,
밀도(분당 k개, k ∈ {6, 10, 15, 20, 25})만큼 높은 순으로 남긴다. 밀도는 정답을 보지 않고 미리 정한 격자다.
임베딩은 저장소 밖 local-data/ek100_work/emb/<model>/<video>.npy (라이선스).
실행: <venv>/python s1_signals.py --selection selection_dev.json   →  runs/s1_clip/<video>/pred.json
"""
import argparse
import json
import pathlib

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
WORK = pathlib.Path(r"C:/Users/rlead/Desktop/git/robotable_hj_workspace/local-data/ek100_work")
MODEL, PRETRAINED = "ViT-B-16", "laion2b_s34b_b88k"
DENSITIES = (6, 10, 15, 20, 25)
WINDOWS = (1, 2)


def load_model(name):
    """name = open_clip '<arch>/<pretrained>' 또는 'dinov2_vitb14' 같은 torch.hub DINOv2."""
    import torch
    if name.startswith("dinov2"):
        import torchvision.transforms as T
        m = torch.hub.load("facebookresearch/dinov2", name).cuda().eval()
        pre = T.Compose([T.Resize(224, interpolation=T.InterpolationMode.BICUBIC), T.CenterCrop(224), T.ToTensor(),
                         T.Normalize((0.485, 0.456, 0.406), (0.229, 0.224, 0.225))])
        return (lambda x: m(x)), pre
    import open_clip
    arch, pt = name.split("/")
    m, _, pre = open_clip.create_model_and_transforms(arch, pretrained=pt, device="cuda")
    m.eval()
    return m.encode_image, pre


def embed(videos, name=None):
    import torch
    from PIL import Image
    name = name or f"{MODEL}/{PRETRAINED}"
    out_dir = WORK / "emb" / name.replace("/", "_")
    if all((out_dir / f"{v}.npy").exists() for v in videos):
        return out_dir
    enc, pre = load_model(name)
    out_dir.mkdir(parents=True, exist_ok=True)
    out_dir.mkdir(parents=True, exist_ok=True)
    for v in videos:
        p = out_dir / f"{v}.npy"
        if p.exists():
            continue
        files = sorted((WORK / "frames_1fps_640" / v).glob("*.jpg"))
        feats = []
        with torch.no_grad(), torch.autocast("cuda"):
            for i in range(0, len(files), 64):
                x = torch.stack([pre(Image.open(f).convert("RGB")) for f in files[i:i + 64]]).cuda()
                f = enc(x).float()
                feats.append(torch.nn.functional.normalize(f, dim=-1).cpu().numpy())
        np.save(p, np.concatenate(feats))
        print(v, len(files), flush=True)
    return out_dir


def scores(e: np.ndarray, w: int) -> np.ndarray:
    """s[i] = 초 i-0.5 경계 점수(i=1..n-1)."""
    n = len(e)
    s = np.zeros(n)
    for i in range(1, n):
        a, b = e[max(0, i - w):i].mean(0), e[i:min(n, i + w)].mean(0)
        s[i] = 1 - a @ b / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-9)
    return s


def pick(s: np.ndarray, k: int, gap: int = 2) -> list:
    order = np.argsort(-s[1:]) + 1
    chosen = []
    for i in order:
        if len(chosen) >= k:
            break
        if all(abs(i - j) >= gap for j in chosen):
            chosen.append(int(i))
    return sorted(i - 0.5 for i in chosen)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--selection", required=True)
    ap.add_argument("--model", help="open_clip '<arch>/<pretrained>' 또는 dinov2_vitb14. 기본 ViT-B-16/laion2b")
    a = ap.parse_args()
    videos = json.loads((HERE / a.selection).read_text(encoding="utf-8"))["videos"]
    emb_dir = embed(videos, a.model)
    tag = "" if not a.model else "_" + a.model.replace("/", "_").replace("-", "")[:24]
    for v in videos:
        e = np.load(emb_dir / f"{v}.npy")
        minutes = len(e) / 60
        for w in WINDOWS:
            s = scores(e, w)
            for d in DENSITIES:
                out = HERE / "runs" / f"s1_clip{tag}_w{w}_d{d}" / v
                out.mkdir(parents=True, exist_ok=True)
                (out / "pred.json").write_text(json.dumps({"boundaries": pick(s, round(d * minutes)), "model": a.model or f"{MODEL}/{PRETRAINED}",
                                                           "window": w, "density_per_min": d}))


if __name__ == "__main__":
    main()
