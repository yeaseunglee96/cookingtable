"""마디 4-23 긴 영상 시험용 1초 간격 사진 뽑기. 4-7 prep_frames.one()을 그대로 쓰고(1초마다, 긴 변 1280, JPEG 품질 15) 여러 장을 동시에 뽑는다.
영상은 볼륨 s15p31e109-697-holdout/videos/<vid>.mp4에서 받는다. 사진은 <cache>/one_sec/frames/<vid>/<t>.jpg (smoke.py·long_test.py와 같은 자리).
python prep_long.py --cache <smoke_cache> sha256-…:<초> sha256-…:<초>   (초를 주면 영상 전체를 해독해 길이를 재지 않는다. 4K 영상은 그게 몇 분 걸림)
"""
import argparse, concurrent.futures as cf, pathlib, sys, time, winreg

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "20261112_S15P31E109-701_apifree_pipeline" / "pod"))
import prep_frames  # noqa: E402


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--cache", required=True); ap.add_argument("vids", nargs="+"); ap.add_argument("--workers", type=int, default=12)
    a = ap.parse_args()
    import boto3, imageio_ffmpeg
    E = lambda n: winreg.QueryValueEx(winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment"), n)[0]
    c = boto3.client("s3", endpoint_url="https://s3api-eu-ro-1.runpod.io/", region_name="EU-RO-1",
                     aws_access_key_id=E("RUNPOD_S3_ACCESS_KEY"), aws_secret_access_key=E("RUNPOD_S3_SECRET_KEY"))
    d = pathlib.Path(a.cache) / "one_sec"; d.mkdir(parents=True, exist_ok=True)
    with cf.ThreadPoolExecutor(4) as tx:   # 영상 받기는 동시에
        def get(v):
            mp4 = d / f"{v}.mp4"
            if not mp4.exists():
                c.download_file("f1fzlowvs2", f"s15p31e109-697-holdout/videos/{v}.mp4", str(mp4) + ".part"); (d / f"{v}.mp4.part").rename(mp4)
            return v
        secs = {x.split(":")[0]: (int(x.split(":")[1]) if ":" in x else None) for x in a.vids}
        futs = {v: tx.submit(get, v) for v in secs}
        with cf.ProcessPoolExecutor(a.workers) as px:
            for v in secs:
                futs[v].result(); mp4 = d / f"{v}.mp4"; t0 = time.time()
                n = secs[v] or int(imageio_ffmpeg.count_frames_and_secs(str(mp4))[1])
                jobs = [(mp4, t, d / "frames" / v / f"{t}.jpg") for t in range(n) if not (d / "frames" / v / f"{t}.jpg").exists()]
                list(px.map(prep_frames.one, jobs, chunksize=4))
                print(v, n, "초", len(list((d / "frames" / v).glob("*.jpg"))), "장", round(time.time() - t0), "초 걸림", time.strftime("%H:%M:%S"), flush=True)


if __name__ == "__main__":
    main()
