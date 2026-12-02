"""S15P31E109-399: 클립 앞 120초를 720p·480p 영상으로 만들고 1fps 프레임(JPEG)을 뽑는다. 결과는 cache/(Git 제외).
실행: python prepare.py <clip12> [<clip12> ...]
"""
import json
import pathlib
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]
DATA = ROOT / "data/ai_training_100_20261021"
CAP_S = 120
HEIGHTS = (720, 480)


def main(keys):
    man = {c["clip_sha256"][:12]: c for c in json.loads((DATA / "manifest.json").read_text(encoding="utf-8"))["clips"]}
    for key in keys:
        src = DATA / man[key]["video"]
        for h in HEIGHTS:
            out = HERE / "cache" / key / f"{h}p"
            (out / "frames").mkdir(parents=True, exist_ok=True)
            video = out / "video.mp4"
            if not video.exists():  # 짧은 변 h, 종횡비 유지, 무음
                subprocess.run(["ffmpeg", "-v", "error", "-y", "-t", str(CAP_S), "-i", str(src), "-an",
                                "-vf", f"scale=-2:{h}", "-c:v", "libx264", "-crf", "18", str(video)], check=True)
            if not any((out / "frames").iterdir()):  # 1fps, 초 t 의 프레임 = frames/t.jpg
                subprocess.run(["ffmpeg", "-v", "error", "-i", str(video), "-vf", "fps=1", "-q:v", "3", "-start_number", "0",
                                str(out / "frames" / "%04d.jpg")], check=True)
            n = len(list((out / "frames").glob("*.jpg")))
            print(key, f"{h}p", n, "frames", round(sum(p.stat().st_size for p in (out / "frames").glob("*.jpg")) / 1e6, 1), "MB")


if __name__ == "__main__":
    main(sys.argv[1:])
