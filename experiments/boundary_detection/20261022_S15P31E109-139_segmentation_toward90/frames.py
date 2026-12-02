"""CLIP 미세조정용 프레임 캐시: 2fps, 짧은 변 224 bicubic 후 가운데 224×224 (CLIP 전처리와 같은 자르기).

  python frames.py
"""
import cv2
import numpy as np

from common import CACHE, sheet_videos

FPS = 2.0


def main():
    out_dir = CACHE / "frames224"
    out_dir.mkdir(parents=True, exist_ok=True)
    for v in sheet_videos():
        out = out_dir / f"{v['video_id']}.npy"
        if out.exists():
            continue
        cap = cv2.VideoCapture(str(v["path"]))
        native = cap.get(cv2.CAP_PROP_FPS)
        idx, nxt, frames = 0, 0.0, []
        while cap.grab():
            t = idx / native
            idx += 1
            if t + 1e-6 < nxt:
                continue
            ok, img = cap.retrieve()
            if not ok:
                continue
            h, w = img.shape[:2]
            s = 224 / min(h, w)
            img = cv2.resize(img, (max(224, round(w * s)), max(224, round(h * s))), interpolation=cv2.INTER_CUBIC)
            y0, x0 = (img.shape[0] - 224) // 2, (img.shape[1] - 224) // 2
            frames.append(cv2.cvtColor(img[y0:y0 + 224, x0:x0 + 224], cv2.COLOR_BGR2RGB))
            nxt += 1 / FPS
        cap.release()
        np.save(out, np.stack(frames))
        print(v["sheet"], len(frames), flush=True)


if __name__ == "__main__":
    main()
