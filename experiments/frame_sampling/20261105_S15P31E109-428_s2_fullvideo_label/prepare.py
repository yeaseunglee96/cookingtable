"""S15P31E109-428: 클립 전체 길이의 480p 1fps 프레임(JPEG)을 뽑는다. 결과는 cache/(Git 제외).

-399 prepare.py와 같은 규격(짧은 변 480, 1fps, -q:v 3, 초 t의 프레임 = frames/t.jpg)이다. -399는 앞 120초만 잘라 다시
인코딩한 뒤 뽑았고, 여기서는 원본에서 바로 뽑는다(전체 길이를 다시 인코딩하는 시간을 줄이려는 것).
실행: python prepare.py <clip12> [...] 또는 python prepare.py --split dev|test
"""
import json
import pathlib
import subprocess
import sys

from coverage import load

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]
DATA = ROOT / "data/ai_training_100_20261021"


def main(args):
    man = {c["clip_sha256"][:12]: c for c in json.loads((DATA / "manifest.json").read_text(encoding="utf-8"))["clips"]}
    keys = [c["key"] for c in load() if c["part"] == args[1]] if args[:1] == ["--split"] else args
    for key in keys:
        out = HERE / "cache" / key / "480p" / "frames"
        out.mkdir(parents=True, exist_ok=True)
        if not any(out.iterdir()):
            subprocess.run(["ffmpeg", "-v", "error", "-i", str(DATA / man[key]["video"]), "-an", "-vf", "fps=1,scale=-2:480",
                            "-q:v", "3", "-start_number", "0", str(out / "%04d.jpg")], check=True)
        print(key, len(list(out.glob("*.jpg"))), "frames", flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
