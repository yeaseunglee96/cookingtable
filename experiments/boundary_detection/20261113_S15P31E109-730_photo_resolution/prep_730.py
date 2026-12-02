"""마디 4-21 입력 사진 뽑기. 원본 영상에서 마디 4-7과 같은 시각(4-7 input_manifest의 times: 0,3,6,…< n, 최대 160장)의 장면을
한 번 풀 해상도로 뽑아(ffmpeg 입력 앞 -ss, 4-7 prep_frames.py와 같은 방식) 세 크기로 줄여 JPEG 품질 75로 저장한다.
  s1920: 긴 변 1920(원본 짧은 변이 1080 이상인 영상만. 원본이 더 크면 줄이고, 작으면 만들지 않는다)
  s1280: 긴 변 1280(원본이 더 작으면 원본 크기 그대로)
  s448 : 긴 변 448
줄이기는 PIL LANCZOS. 원본 해상도는 뽑은 장면의 크기(회전 반영)로 적는다.
python prep_730.py <영상 폴더> <출력 폴더>  → <출력>/<크기>/<영상>/<t>.jpg, <출력>/manifest.json
"""
import concurrent.futures as cf, io, json, pathlib, subprocess, sys, time

ME = pathlib.Path(__file__).resolve().parent
REF = ME.parent / "20261112_S15P31E109-701_apifree_pipeline/runs/20261112_run1/input_manifest.json"
SIZES = {"s1920": 1920, "s1280": 1280, "s448": 448}
QUALITY = 75


def ffmpeg():
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def one(args):
    video, t, out, v = args
    from PIL import Image
    r = subprocess.run([ffmpeg(), "-hide_banner", "-loglevel", "error", "-ss", f"{t:.3f}", "-i", str(video), "-frames:v", "1",
                        "-f", "image2pipe", "-vcodec", "png", "-"], capture_output=True, check=True)
    im = Image.open(io.BytesIO(r.stdout)).convert("RGB")
    res = {}
    for name, L in SIZES.items():
        if name == "s1920" and min(im.size) < 1080:
            continue
        s = min(1.0, L / max(im.size))
        x = im.resize((round(im.width * s), round(im.height * s)), Image.LANCZOS) if s < 1.0 else im
        b = io.BytesIO(); x.save(b, format="JPEG", quality=QUALITY)
        p = out / name / v / f"{t}.jpg"; p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(b.getvalue())
        res[name] = (list(x.size), len(b.getvalue()))
    return t, list(im.size), res


def main():
    vids, out = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
    ref = json.loads(REF.read_text(encoding="utf-8"))["videos"]
    man = dict(rule="4-7 times; full-res frame via ffmpeg -ss before -i; PIL LANCZOS to long side {1920 (only if short side>=1080), 1280, 448}; JPEG quality 75", videos={})
    t0 = time.time()
    with cf.ProcessPoolExecutor(12) as ex:
        for v, m in ref.items():
            rs = list(ex.map(one, [(vids / f"{v}.mp4", t, out, v) for t in m["times"]]))
            orig = rs[0][1]
            sizes = {n: dict(size=rs[0][2][n][0], bytes_mean=sum(r[2][n][1] for r in rs) / len(rs)) for n in SIZES if n in rs[0][2]}
            man["videos"][v] = dict(set=m["set"], seconds=m["seconds"], every=m["every"], times=m["times"], original_size=orig, sizes=sizes)
            print(v, orig, len(rs), {n: (x["size"], round(x["bytes_mean"] / 1024, 1)) for n, x in sizes.items()}, f"{time.time() - t0:.0f}s", flush=True)
    (out / "manifest.json").write_text(json.dumps(man, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
