"""S15P31E109-408: 120초가 넘는 AI100 클립(dev·test)의 1fps 448px 프레임을 만든다(모델 호출 0).

402 run_luna.frames_1fps·frames_at과 같은 규격: ffmpeg fps=1:round=near,scale=640:-2, -q:v 4, 파일 이름 = 초 번호(0부터)
→ Pillow LANCZOS로 폭 448(높이는 짝수로 반올림), JPEG quality 85. 640px 중간 파일은 지운다.
출력: cache/frames_448/<clip12>/%05d.jpg 와 _done.json(프레임 수·원본 해시). 이미 끝난 클립은 건너뛴다.
실행(Pillow 필요): python prepare_frames.py [--workers 4]
"""
import argparse
import concurrent.futures
import json
import pathlib
import shutil
import subprocess
import sys

from PIL import Image

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]
DATA = ROOT / "data/ai_training_100_20261021"
sys.path.insert(0, str(ROOT / "experiments/frame_sampling/20261103_S15P31E109-399_s2_ai100_s1margin"))
import coverage  # noqa: E402

coverage.CAP_S = 10 ** 6
OUT = HERE / "cache" / "frames_448"


def targets():
    return [c for c in coverage.load_clips() if c["n"] > 120]


def one(c, video):
    out = OUT / c["key"]
    done = out / "_done.json"
    if done.exists():
        return json.loads(done.read_text(encoding="utf-8"))
    tmp = HERE / "cache" / "frames_640_tmp" / c["key"]
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", str(video), "-vf", "fps=1:round=near,scale=640:-2",
                    "-q:v", "4", "-start_number", "0", "-y", str(tmp / "%05d.jpg")], check=True)
    out.mkdir(parents=True, exist_ok=True)
    src = sorted(tmp.glob("*.jpg"))
    for p in src:
        im = Image.open(p)
        im.resize((448, round(im.height * 448 / im.width / 2) * 2), Image.LANCZOS).save(out / p.name, quality=85)
    shutil.rmtree(tmp)
    rec = {"clip": c["key"], "split": c["split"], "frames": len(src), "duration_s": c["dur"], "n": c["n"]}
    done.write_text(json.dumps(rec), encoding="utf-8")
    return rec


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    man = {m["clip_sha256"][:12]: m for m in json.loads((DATA / "manifest.json").read_text(encoding="utf-8"))["clips"]}
    cs = targets()
    with concurrent.futures.ThreadPoolExecutor(a.workers) as pool:
        for r in pool.map(lambda c: one(c, DATA / man[c["key"]]["video"]), cs):
            print(json.dumps(r), flush=True)
    print("clips", len(cs))


if __name__ == "__main__":
    main()
