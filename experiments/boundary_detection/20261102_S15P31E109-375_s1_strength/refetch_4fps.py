"""S15P31E109-375: 개발(또는 잠금) 영상 원본을 다시 받아 4fps 320px 흑백 프레임만 뽑고 원본은 바로 지운다.

369 전체 영상: 원격 MP4 전체를 범위 요청으로 받는다(sha256은 369 삭제 전 기록과 대조).
371 구간: 371 fetch_windows.fetch로 같은 창을 다시 자른다(클립 0초 = 원본 start_s).
1fps 프레임과 시각을 맞추려고 같은 ffmpeg fps 필터(round=near)를 쓴다: 4fps 파일 번호 n = n/4초.
실행: python refetch_4fps.py dev|locked <동시 수>
"""
import hashlib
import json
import pathlib
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

import lab
import fetch_train as ft  # noqa: F401  (fw 경로 설정)

fw = ft.fw
TMP = lab.ROOT / "local-data/ek100_refetch375"
OUT4 = lab.WORK / "frames_4fps_320g"
SHA369 = {l.split()[2].replace(".MP4", ""): l.split()[0] for l in
          (lab.B / "20261101_S15P31E109-371_ek100_stable_view/ek100_369_videos_sha256.txt").read_text(encoding="utf-8").splitlines()[1:]}


def extract(src, vid):
    out = OUT4 / vid
    out.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", str(src), "-vf", "fps=4:round=near,scale=320:-2,format=gray",
                    "-q:v", "5", "-start_number", "0", "-y", str(out / "%05d.jpg")], check=True)
    (out / "_done.json").write_text(json.dumps({"frames": len(list(out.glob("*.jpg")))}))


def full_video(vid):
    if (OUT4 / vid / "_done.json").exists():
        return vid, "skip"
    url, size = fw.remote(vid)
    p = TMP / f"{vid}.MP4"
    p.parent.mkdir(parents=True, exist_ok=True)
    open(p, "wb").close()
    fw.fill(url, p, 0, size - 1)
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for blk in iter(lambda: fh.read(8 << 20), b""):
            h.update(blk)
    sha = h.hexdigest()
    ok = sha == SHA369.get(vid)
    if ok:
        extract(p, vid)
    p.unlink()
    return vid, "ok" if ok else f"SHA MISMATCH {sha[:12]}"


def window(clip_id, c):
    if (OUT4 / clip_id / "_done.json").exists():
        return clip_id, "skip"
    fw.OUT = TMP
    fw.HERE = TMP
    row = fw.fetch({"video_id": c["video_id"], "start_s": c["start_s"], "dur_s": c["dur_s"]})
    clip = TMP / "clips" / f"{clip_id}.mp4"
    if row is None or not clip.exists():
        return clip_id, "FAIL"
    same = row["sha256"] == c["sha256"]
    extract(clip, clip_id)
    clip.unlink()
    return clip_id, "ok" + ("" if same else " (sha differs: re-encode)")


def main():
    split, par = sys.argv[1], int(sys.argv[2])
    sels = {"dev": (["selection_dev.json"], "selection_stable_dev.json"),
            "locked": (["selection_heldout.json", "selection_heldout2.json"], "selection_stable_test.json")}[split]
    jobs = []
    for f in sels[0]:
        for v in json.loads((lab.B / "20261101_S15P31E109-369_ek100_luna_seg" / f).read_text(encoding="utf-8"))["videos"]:
            jobs.append(lambda v=v: full_video(v))
    sel = json.loads((lab.B / "20261101_S15P31E109-371_ek100_stable_view" / sels[1]).read_text(encoding="utf-8"))
    for cid, c in sel["clips"].items():
        jobs.append(lambda cid=cid, c=c: window(cid, c))
    with ThreadPoolExecutor(par) as ex:
        for f in [ex.submit(j) for j in jobs]:
            try:
                print(*f.result(), flush=True)
            except Exception as e:  # noqa: BLE001
                print("FAIL", repr(e)[:300], flush=True)
    print("done", flush=True)


if __name__ == "__main__":
    main()
