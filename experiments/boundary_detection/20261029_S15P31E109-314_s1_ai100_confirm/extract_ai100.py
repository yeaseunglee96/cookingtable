"""AI100 클립 앞 cap_s초(config_v2: 120초)의 Gemma·IVN·PE-Core 특징 추출(라벨을 읽지 않음, 모델 API 호출 없음).

  python extract_ai100.py verify                    # 영상 sha256 == clip_sha256 확인 → runs/inputs.json
  python extract_ai100.py repair gemma ivn          # 재시작: 깨진 특징 파일을 지우고 남은 클립만 이어서 추출
  python extract_ai100.py gemma ivn pecore [--only key ...] [--limit N] [--ivn-batch 2]
                                                   # → cache/<key>/<encoder>.npz (n초, D), runs/extract_log.jsonl

gemma  : google/embeddinggemma-2 @914f7f8, sentence-transformers 공식 구현, 280토큰, BF16 계산·FP32 저장.
         s1bench full 경로와 같은 표본(fps=4 후 4장마다 1장, 원본 해상도 전체 프레임).
ivn    : 20261021_nokey_internvideo_next_features/extract.py 의 load_model·features 그대로.
         fps=4, 짧은 변 224 + 중앙 224, 초마다 그 초를 가운데에 둔 4초 16장 창. 'clip' 벡터 사용, 길이는 Gemma 행 수.
pecore : S15P31E109-302 extract_encoders.run_image 와 같은 전처리(fps=1, 짧은 변 384, timm 기본 변환, FP16).
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import subprocess
import time
from pathlib import Path

import numpy as np

from ai100 import CAP, HERE, ROOT, clips, sha256

CACHE = HERE / "cache"
RUNS = HERE / "runs"
IVN_SRC = ROOT / "experiments/boundary_detection/20261021_nokey_internvideo_next_features/extract.py"
GEMMA_ID, GEMMA_REV = "google/embeddinggemma-2", "914f7f89142e33e77833254d9c9b90c3cef7303b"
PECORE_ID = "vit_pe_core_large_patch14_336.fb"
# 고정 리비전 파일을 구간 요청으로 받아 sha256(LFS)까지 확인한 로컬 폴더(허브 Xet 전송이 멈춰 S15P31E109-134 방식 사용)
MODELS = Path(r"C:\Users\SSAFY\models")
GEMMA_DIR = MODELS / "embeddinggemma-2_914f7f8"
IVN_DIR = MODELS / "internvideo_next_large_b144959"


def ffmpeg():
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def size(path):
    """ffmpeg 가 디코딩하는 (가로, 세로). cv2 는 가상환경에서 DLL 오류가 나 쓰지 않는다."""
    import imageio_ffmpeg
    gen = imageio_ffmpeg.read_frames(str(path))
    meta = next(gen)
    gen.close()
    return tuple(int(x) for x in meta["size"])


def stream(path, vf, w, h, extra=()):
    """앞 CAP초를 vf 로 디코딩해 (h, w, 3) RGB 프레임을 하나씩 낸다."""
    cmd = [ffmpeg(), "-hide_banner", "-loglevel", "error", "-threads", "2", "-i", str(path), "-an", "-sn",
           "-vf", vf, *extra, "-t", str(CAP), "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1"]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=10**7)
    n = w * h * 3
    try:
        while True:
            b = p.stdout.read(n)
            if len(b) < n:
                assert len(b) == 0, "잘린 프레임"
                break
            yield np.frombuffer(b, np.uint8).reshape(h, w, 3)
    finally:
        p.kill()
        p.wait()


def save(out, **arrays):
    """임시 파일에 쓴 뒤 이름을 바꾼다. 중간에 꺼져도 반쯤 써진 npz 가 완료 파일로 남지 않는다."""
    tmp = out.with_name(out.stem + ".tmp.npz")
    np.savez_compressed(tmp, **arrays)
    tmp.replace(out)


def repair(vs):
    """재시작 전 점검: 열리지 않는 특징 파일·임시 파일을 지워 다시 뽑게 한다(캐시는 다시 만들 수 있음)."""
    removed = []
    for p in sorted(CACHE.rglob("*.npz")):
        try:
            if p.name.endswith(".tmp.npz"):
                raise ValueError("임시 파일")
            with np.load(p) as z:
                assert np.isfinite(z["x"]).all()
        except Exception as e:  # noqa: BLE001
            removed.append(f"{p.relative_to(CACHE)}: {type(e).__name__}")
            p.unlink()
    print(json.dumps({"repair_removed": removed}, ensure_ascii=False), flush=True)


def log(enc, key, n, sec, **extra):
    line = json.dumps({"encoder": enc, "key": key, "seconds_of_video": n, "wall_s": round(sec, 1), **extra})
    print(line, flush=True)
    with open(RUNS / "extract_log.jsonl", "a", encoding="utf-8") as f:
        f.write(line + "\n")


def run_gemma(vs):
    import torch
    from PIL import Image
    from sentence_transformers import SentenceTransformer
    assert json.loads((GEMMA_DIR / "download-receipt.json").read_text())["revision"] == GEMMA_REV
    model = SentenceTransformer(str(GEMMA_DIR), device="cuda", local_files_only=True,
                                model_kwargs={"torch_dtype": torch.bfloat16, "attn_implementation": "sdpa"},
                                config_kwargs={"audio_config": None})
    model[0].processor.image_processor.max_soft_tokens = 280
    model.eval()

    def enc(batch):
        return model.encode([{"image": Image.fromarray(f)} for f in batch], batch_size=len(batch),
                            normalize_embeddings=True, show_progress_bar=False, convert_to_numpy=True)
    for v in vs:
        out = CACHE / v["key"] / "gemma.npz"
        if out.exists():
            continue
        out.parent.mkdir(parents=True, exist_ok=True)
        t0 = time.time()
        w, h = size(v["path"])
        feats, batch = [], []
        for f in stream(v["path"], r"fps=4,select=not(mod(n\,4))", w, h, ("-fps_mode", "passthrough")):
            batch.append(f)
            if len(batch) == 32:
                feats.append(enc(batch))
                batch = []
        if batch:
            feats.append(enc(batch))
        x = np.concatenate(feats).astype(np.float32)
        assert x.shape[1] == 768 and np.isfinite(x).all()
        save(out, x=x, timestamps=np.arange(len(x), dtype=np.float32), model=GEMMA_ID,
                            revision=GEMMA_REV, dtype="bfloat16", storage_dtype="float32", tokens=280)
        log("gemma", v["key"], len(x), time.time() - t0)


IVN_BATCH = 4  # 원 실험 기본값. 6GB GPU에서는 VRAM이 넘쳐 공유 메모리로 밀리므로 --ivn-batch 2 사용(값 차이는 FP16 반올림, README 참고)


def run_ivn(vs):
    import huggingface_hub
    spec = importlib.util.spec_from_file_location("ivn_extract", IVN_SRC)
    X = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(X)
    assert json.loads((IVN_DIR / "download-receipt.json").read_text())["revision"] == X.REVISION
    # load_model 은 함수 안에서 snapshot_download 를 불러 경로를 얻는다. 원 실험의 다른 PC 캐시 대신 확인된 로컬 폴더를 돌려준다.
    huggingface_hub.snapshot_download = lambda *a, **k: str(IVN_DIR)
    model, _ = X.load_model()
    S = X.SIZE
    for v in vs:
        out = CACHE / v["key"] / "ivn.npz"
        g = CACHE / v["key"] / "gemma.npz"
        if out.exists() or not g.exists():
            continue
        t0 = time.time()
        w, h = size(v["path"])
        scale = f"scale=-2:{S}" if w >= h else f"scale={S}:-2"
        sw, sh = (round(w * S / h / 2) * 2, S) if w >= h else (S, round(h * S / w / 2) * 2)
        top, left = (sh - S) // 2, (sw - S) // 2
        fr = np.stack([f[top:top + S, left:left + S] for f in stream(v["path"], f"fps=4,{scale}:flags=bilinear", sw, sh)])
        # Gemma 행과 같은 1초 격자. v1(300초)로 뽑은 Gemma 는 행이 더 많으므로 이번 사용 길이의 4fps 프레임 수로 자른다
        n1 = min(len(np.load(g)["x"]), (len(fr) + 3) // 4)
        assert len(fr) >= 4 * (n1 - 1) + 1, (v["key"], len(fr), n1)
        _, clip = X.features(model, fr, n1, batch=IVN_BATCH)
        save(out, x=clip, timestamps=np.arange(n1, dtype=np.float32), model=X.MODEL_ID, revision=X.REVISION)
        log("ivn", v["key"], n1, time.time() - t0, batch=IVN_BATCH)


def run_pecore(vs):
    import timm
    import torch
    from PIL import Image
    model = timm.create_model(PECORE_ID, pretrained=True).cuda().half().eval()
    tf = timm.data.create_transform(**timm.data.resolve_data_config({}, model=model))
    for v in vs:
        out = CACHE / v["key"] / "pecore.npz"
        if out.exists():
            continue
        out.parent.mkdir(parents=True, exist_ok=True)
        t0 = time.time()
        W, H = size(v["path"])
        w, h = (round(W * 384 / H / 2) * 2, 384) if H <= W else (384, round(H * 384 / W / 2) * 2)
        fr = list(stream(v["path"], f"fps=1,scale={w}:{h}", w, h))
        feats = []
        with torch.inference_mode():
            for i in range(0, len(fr), 32):
                x = torch.stack([tf(Image.fromarray(f)) for f in fr[i:i + 32]]).cuda().half()
                feats.append(model(x).float().cpu().numpy())
        x = np.concatenate(feats).astype(np.float32)
        save(out, x=x, timestamps=np.arange(len(x), dtype=np.float32), model=PECORE_ID)
        log("pecore", v["key"], len(x), time.time() - t0)


def verify(vs):
    rows = []
    for v in vs:
        got = sha256(v["path"])
        rows.append(dict(key=v["key"], clip_sha256=v["clip_sha256"], ok=got == v["clip_sha256"],
                         duration_s=v["duration_s"], used_s=v["used_s"]))
    bad = [r["key"] for r in rows if not r["ok"]]
    (RUNS / "inputs.json").write_text(json.dumps(dict(clips=len(rows), mismatched=bad, rows=rows), indent=1), encoding="utf-8")
    print(f"{len(rows)} clips, mismatched {len(bad)}: {bad}")


def main():
    global IVN_BATCH
    ap = argparse.ArgumentParser()
    ap.add_argument("steps", nargs="+", choices=["verify", "repair", "gemma", "ivn", "pecore"])
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--ivn-batch", type=int, default=IVN_BATCH, help="IVN features() 배치(기본 4, 6GB GPU는 2 권장)")
    a = ap.parse_args()
    IVN_BATCH = a.ivn_batch
    vs = sorted(clips().values(), key=lambda v: v["key"])
    if a.only:
        vs = [v for v in vs if v["key"] in a.only]
    vs = vs[:a.limit]
    RUNS.mkdir(exist_ok=True)
    for s in a.steps:
        {"verify": verify, "repair": repair, "gemma": run_gemma, "ivn": run_ivn, "pecore": run_pecore}[s](vs)


if __name__ == "__main__":
    main()
