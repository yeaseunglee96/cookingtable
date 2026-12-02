"""앱 휴대폰 조건의 입력 사진과 묶음 사진을 만든다(세 길이 같은 사진을 쓴다).

앱(readserve.ts 47~54행): 시각 0, 3, 6, … < n초(n = 영상 길이의 정수 초)마다 한 장, JPEG 품질 0.15, 최대 160장.
여기서: ffmpeg로 그 시각의 장면을 뽑아(입력 앞 -ss, 정확한 탐색) 긴 변이 1280보다 크면 1280으로 줄이고(LANCZOS)
PIL JPEG 품질 15로 저장한다. n은 마디 1-카 selection.json의 read_s(ffmpeg로 잰 길이의 정수 부분)다.
python prep_frames.py <영상 폴더> <selection.json> <출력 폴더>
출력: <출력>/frames/<영상>/<t>.jpg, <출력>/sheets/<영상>/<k>.jpg, <출력>/manifest.json
"""
import concurrent.futures as cf, hashlib, io, json, pathlib, subprocess, sys, time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import app_flow  # noqa: E402

EVERY, MAX_FRAMES, LONG = 3, 160, 1280


def ffmpeg():
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def one(args):
    video, t, dst = args
    from PIL import Image
    r = subprocess.run([ffmpeg(), "-hide_banner", "-loglevel", "error", "-ss", f"{t:.3f}", "-i", str(video), "-frames:v", "1",
                        "-f", "image2pipe", "-vcodec", "png", "-"], capture_output=True, check=True)
    im = Image.open(io.BytesIO(r.stdout)).convert("RGB")
    s = min(1.0, LONG / max(im.size))
    if s < 1.0:
        im = im.resize((round(im.width * s), round(im.height * s)), Image.LANCZOS)
    b = io.BytesIO(); im.save(b, format="JPEG", quality=15)
    dst.parent.mkdir(parents=True, exist_ok=True); dst.write_bytes(b.getvalue())
    return t, im.size


def main():
    vids, sel, out = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2]), pathlib.Path(sys.argv[3])
    clips = json.loads(sel.read_text(encoding="utf-8"))["clips"]
    man = dict(rule="t = 0,3,6,... < read_s; long side <= 1280 LANCZOS; JPEG quality 15 (PIL)", videos={})
    t0 = time.time()
    with cf.ProcessPoolExecutor(16) as ex:
        for c in clips:
            v = c["clip"]; n = int(c["read_s"]); times = [t for t in range(0, n, EVERY)]
            assert len(times) <= MAX_FRAMES, (v, len(times))
            res = list(ex.map(one, [(vids / f"{v}.mp4", t, out / "frames" / v / f"{t}.jpg") for t in times]))
            fr = [(t, (out / "frames" / v / f"{t}.jpg").read_bytes()) for t in times]
            sh = app_flow.sheets(fr)
            for k, b in enumerate(sh):
                p = out / "sheets" / v / f"{k}.jpg"; p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(b)
            man["videos"][v] = dict(set=c["set"], seconds=n, every=EVERY, times=times, size=list(res[0][1]), n_sheets=len(sh),
                                    frames_bytes=sum(len(b) for _, b in fr),
                                    frames_sha256=hashlib.sha256(b"".join(b for _, b in fr)).hexdigest())
            print(v, len(times), "장", res[0][1], f"{time.time() - t0:.0f}s", flush=True)
    (out / "manifest.json").write_text(json.dumps(man, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
