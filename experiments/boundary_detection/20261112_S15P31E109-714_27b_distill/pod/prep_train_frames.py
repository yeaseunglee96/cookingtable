"""학습 클립 65개의 입력 사진을 앱 휴대폰 조건으로 만든다(모델 호출 없음).

클립 파일은 LFS에만 있으므로, 볼륨의 원본(s15p31e109-559-ai300/sources/<ID>.mp4)에서 클립과 같은 자르기를 해 직접 뽑는다:
원본 시각 = keep_start + t, crop=w:h:x:y(manifest의 crop_xywh). 그 뒤는 701 prep_frames.py와 같다:
긴 변이 1280보다 크면 1280으로(LANCZOS), PIL JPEG 품질 15. 클립(crf18 재인코딩)을 거치지 않으므로 화질이 아주 조금 다를 수 있다.
python prep_train_frames.py <볼륨 루트> <train_clips.json> <출력 폴더>  → <출력>/frames/<클립>/<t>.jpg, <출력>/manifest.json
"""
import concurrent.futures as cf, hashlib, io, json, pathlib, subprocess, sys, time

LONG = 1280


def ffmpeg():
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def one(args):
    src, ts, crop, dst = args
    from PIL import Image
    x, y, w, h = crop
    r = subprocess.run([ffmpeg(), "-hide_banner", "-loglevel", "error", "-ss", f"{ts:.3f}", "-i", str(src), "-frames:v", "1",
                        "-vf", f"crop={w}:{h}:{x}:{y}", "-f", "image2pipe", "-vcodec", "png", "-"], capture_output=True, check=True)
    im = Image.open(io.BytesIO(r.stdout)).convert("RGB")
    s = min(1.0, LONG / max(im.size))
    if s < 1.0:
        im = im.resize((round(im.width * s), round(im.height * s)), Image.LANCZOS)
    b = io.BytesIO(); im.save(b, format="JPEG", quality=15)
    dst.parent.mkdir(parents=True, exist_ok=True); dst.write_bytes(b.getvalue())
    return im.size


def main():
    vol, lst, out = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2]), pathlib.Path(sys.argv[3])
    clips = json.loads(lst.read_text(encoding="utf-8"))["clips"]
    man = dict(rule="t = 0,3,6,... < duration, max 160; source keep_start+t, crop; long side <= 1280 LANCZOS; JPEG quality 15 (PIL)", videos={})
    t0 = time.time()
    with cf.ProcessPoolExecutor(16) as ex:
        for c in clips:
            v = c["clip"]
            jobs = [(vol / c["source_volume"], c["keep_start"] + t, c["crop_xywh"], out / "frames" / v / f"{t}.jpg") for t in c["times"]]
            try:
                sizes = list(ex.map(one, jobs))
            except Exception as e:
                print(v, "실패", e, flush=True); continue
            fr = [(out / "frames" / v / f"{t}.jpg").read_bytes() for t in c["times"]]
            man["videos"][v] = dict(seconds=int(c["duration_s"]), every=3, times=c["times"], size=list(sizes[0]),
                                    frames_sha256=hashlib.sha256(b"".join(fr)).hexdigest())
            print(v, len(c["times"]), "장", sizes[0], f"{time.time() - t0:.0f}s", flush=True)
    (out / "manifest.json").write_text(json.dumps(man, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
