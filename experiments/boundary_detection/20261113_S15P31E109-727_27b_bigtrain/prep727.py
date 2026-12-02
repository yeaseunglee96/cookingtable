"""마디 4-20 사진 만들기(PC, 모델 호출 없음). 4-15 prep_train.py와 같은 규칙을 클립 목록만 바꿔 쓴다.

사진: 4-7 prep_frames.one() 그대로(ffmpeg 정확한 탐색 한 장, 긴 변 1280 LANCZOS, JPEG 품질 15).
간격: 앱 readEvery(n) = max(3, ceil(n/160/3)*3). 묶음 사진: 4-7 app_flow.sheets() 그대로.
  train 모드: 학습에 더하는 클립(video_count.json에서 use=True이고 AI300이 아닌 것). 어긋남 o = 0, 1, 2(4-15와 같음).
  locked 모드: 잠근 59클립(AI300 잠근 채널 35 + 잠금 묶음 2의 24). 어긋남 0만(앱과 똑같은 시각). 해상도로 빼지 않는다.
python prep727.py train  <저장소 루트> <video_count.json> <WORK> [--ai100-root <AI100 클립이 받아져 있는 저장소 루트>]
python prep727.py locked <저장소 루트> <video_count.json> <WORK> --lock2-dir <잠금 묶음 2 클립 폴더(<sha>.mp4)>
출력: <WORK>/frames/<id>/<t>.jpg, <WORK>/sheets/<id>_o<o>/<k>.jpg, <WORK>/manifest.json(4-15 teach.py·make_examples.py가 읽는 꼴)
"""
import argparse, concurrent.futures as cf, hashlib, json, math, pathlib, sys, time

ME = pathlib.Path(__file__).resolve().parent
P701 = ME.parent / "20261112_S15P31E109-701_apifree_pipeline"
sys.path.insert(0, str(P701 / "pod"))
import app_flow  # noqa: E402
import prep_frames as PF  # noqa: E402


def read_every(n):
    e = max(3, math.ceil(n / 160 / 3) * 3)
    return e if e <= 12 else 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["train", "locked"]); ap.add_argument("root"); ap.add_argument("count"); ap.add_argument("work")
    ap.add_argument("--ai100-root", default=None); ap.add_argument("--lock2-dir", default=None); ap.add_argument("--procs", type=int, default=12)
    ap.add_argument("--bundles", default="", help="train 모드에서 이 묶음만(쉼표). 한도가 모자라 채널이 많은 묶음을 먼저 만들 때(2026-11-13 07:25)")
    a = ap.parse_args()
    root, work = pathlib.Path(a.root), pathlib.Path(a.work); work.mkdir(parents=True, exist_ok=True)
    cnt = json.loads(pathlib.Path(a.count).read_text(encoding="utf-8"))
    items = []   # (id, src path, seconds, meta)
    if a.mode == "train":
        offsets = (0, 1, 2)
        for c in cnt["clips"]:
            if not c["use"] or c["bundle"] == "AI300" or (a.bundles and c["bundle"] not in a.bundles.split(",")):
                continue
            base = pathlib.Path(a.ai100_root) if (c["bundle"] == "AI100" and a.ai100_root) else root
            if c["bundle"] == "company" and a.ai100_root:
                base = pathlib.Path(a.ai100_root)
            items.append((c["clip"][:16], base / c["video"], c["seconds"], c))
    else:
        offsets = (0,)
        for c in cnt["clips"]:
            if c["bundle"] == "AI300" and "locked_channel" in c["exclude"]:
                items.append((c["clip"][:16], root / c["video"], c["seconds"], dict(c, locked_set="ai300_locked35")))
        lm = json.loads((root / "data/locked2_20261112/manifest.json").read_text(encoding="utf-8"))
        for c in lm["clips"]:
            items.append((c["clip_sha256"][:16], pathlib.Path(a.lock2_dir) / f"{c['clip_sha256']}.mp4", float(c["duration_s"]),
                          dict(bundle="locked2", clip=c["clip_sha256"], group=c.get("source_group") or c.get("channel"), locked_set="locked2_24",
                               width=c.get("width"), height=c.get("height"))))
    man = dict(mode=a.mode, rule="t = o, o+every, ... < n; every = app readEvery(n); long side <= 1280 LANCZOS; JPEG q15 (4-7 prep_frames.one)",
               offsets=list(offsets), skipped_too_long=[], missing=[], clips={})
    t0 = time.time()
    with cf.ProcessPoolExecutor(a.procs) as ex:
        for cid, src, dur, c in items:
            if not src.exists() or src.stat().st_size < 10000:
                man["missing"].append(dict(id=cid, src=str(src))); print("MISSING", cid, src, flush=True); continue
            n = int(dur); every = read_every(n)
            if not every:
                man["skipped_too_long"].append(cid); continue
            want = sorted({t for o in offsets for t in range(o, n, every)})
            todo = [(src, t, work / "frames" / cid / f"{t}.jpg") for t in want if not (work / "frames" / cid / f"{t}.jpg").exists()]
            list(ex.map(PF.one, todo, chunksize=4))
            ent = dict(clip_sha256=c["clip"], original_sha256=c.get("original"), bundle=c["bundle"], source_group=c.get("group"),
                       size=[c.get("width"), c.get("height")], seconds=n, every=every, locked_set=c.get("locked_set"), offsets={})
            for o in offsets:
                times = list(range(o, n, every))
                fr = [(t, (work / "frames" / cid / f"{t}.jpg").read_bytes()) for t in times]
                sh = app_flow.sheets(fr)
                for k, b in enumerate(sh):
                    p = work / "sheets" / f"{cid}_o{o}" / f"{k}.jpg"; p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(b)
                ent["offsets"][str(o)] = dict(times=times, n_sheets=len(sh), frames_sha256=hashlib.sha256(b"".join(b for _, b in fr)).hexdigest())
            man["clips"][cid] = ent
            print(cid, c["bundle"], n, every, len(want), f"{time.time() - t0:.0f}s", flush=True)
            (work / "manifest.json").write_text(json.dumps(man, ensure_ascii=False, indent=1), encoding="utf-8")
    (work / "manifest.json").write_text(json.dumps(man, ensure_ascii=False, indent=1), encoding="utf-8")
    print("clips", len(man["clips"]), "skipped", man["skipped_too_long"], "missing", len(man["missing"]))


if __name__ == "__main__":
    main()
