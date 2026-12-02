"""학습 영상(AI300에서 잠근 채널 5개를 뺀 65클립)의 앱 휴대폰 조건 사진과 묶음 사진을 만든다. PC에서 돌린다.

사진 조건은 마디 4-7의 prep_frames.py(같은 함수 one()을 그대로 부름)와 같다: JPEG 품질 15, 긴 변 1280(LANCZOS).
간격은 앱 readsteps.ts readEvery(n) = max(3, ceil(n/160/3)*3)(12 넘으면 앱이 읽지 않음 → 그 클립은 뺀다).
시작 시각만 PREREG 2절의 "어긋남(offset)" o = 0, 1, 2초로 바꿔 같은 클립에서 서로 다른 사진 묶음 셋을 만든다
(o = 0이 앱과 똑같은 시각, 1·2는 같은 간격으로 1·2초 늦은 시각). 묶음 사진은 4-7 app_flow.sheets() 그대로.

python prep_train.py <저장소 루트> <WORK>
출력: <WORK>/frames/<id>/<t>.jpg, <WORK>/sheets/<id>_o<o>/<k>.jpg, <WORK>/manifest.json(겹침 확인 포함)
"""
import concurrent.futures as cf, hashlib, json, math, pathlib, sys, time

ME = pathlib.Path(__file__).resolve().parent
P701 = ME.parent / "20261112_S15P31E109-701_apifree_pipeline"
sys.path.insert(0, str(P701 / "pod"))
import app_flow  # noqa: E402
import prep_frames as PF  # noqa: E402

LOCKED = {  # 장부 TREE.md "잠근 채널 목록"(조율 세션 확정 2026-11-11 15:35)
    "youtube-channel:UCSIWoc8-UscfFmL6ghael-w", "youtube-channel:UCksHBBf3u4_Ii75Wh5k4gVA", "youtube-channel:UCMSz4sDhxu5e5_7ckP-YTRQ",
    "youtube-channel:UCdu-tXLlcOAsCOq9RpwHn6Q", "youtube-channel:UCiJpgco60y7kUznrbQ2PeTg"}
OFFSETS = (0, 1, 2)


def read_every(n):
    e = max(3, math.ceil(n / 160 / 3) * 3)
    return e if e <= 12 else 0


def main():
    root, work = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
    d300 = root / "data/ai_training_300_20261111"
    m = json.loads((d300 / "manifest.json").read_text(encoding="utf-8"))
    clips = [c for c in m["clips"] if c["source_group"] not in LOCKED]
    # 겹침 확인: 채점 23편의 식별값(팀 Dataset 16편은 원본 SHA-256 앞 12자리, 공개 1인칭 7편은 EPIC-KITCHENS 이름)
    ev = json.loads((P701 / "from_697/labels.json").read_text(encoding="utf-8"))["videos"]
    ev_sha = {v.split("-", 1)[1] for v in ev if v.startswith("sha256-")}
    ev_ek = {v.split("_s")[0] for v in ev if not v.startswith("sha256-")}
    ov = [c["clip_sha256"] for c in clips if c["clip_sha256"][:12] in ev_sha or c["original_sha256"][:12] in ev_sha
          or any(k in (c.get("source_url") or "") for k in ev_ek) or "epic" in (c.get("source_url") or "").lower()]
    man = dict(rule="t = o, o+every, ... < n (o in 0,1,2; every = app readEvery(n)); long side <= 1280 LANCZOS; JPEG q15 (4-7 prep_frames.one)",
               source="data/ai_training_300_20261111/manifest.json minus locked channels", locked_channels=sorted(LOCKED),
               overlap_check=dict(eval_videos=len(ev), eval_team16_sha12=sorted(ev_sha), eval_ek=sorted(ev_ek), train_clips=len(clips), overlap=ov),
               skipped_too_long=[], clips={})
    assert not ov, ov
    t0 = time.time()
    with cf.ProcessPoolExecutor(12) as ex:
        for c in clips:
            cid = c["clip_sha256"][:16]; src = d300 / c["video"]
            n = int(c["duration_s"]); every = read_every(n)
            if not every:
                man["skipped_too_long"].append(cid); continue
            want = sorted({t for o in OFFSETS for t in range(o, n, every)})
            todo = [(src, t, work / "frames" / cid / f"{t}.jpg") for t in want if not (work / "frames" / cid / f"{t}.jpg").exists()]
            list(ex.map(PF.one, todo))
            ent = dict(clip_sha256=c["clip_sha256"], original_sha256=c["original_sha256"], source_group=c["source_group"], channel=c.get("channel"),
                       dish=c.get("dish"), size=[c["width"], c["height"]], seconds=n, every=every, offsets={})
            for o in OFFSETS:
                times = list(range(o, n, every))
                fr = [(t, (work / "frames" / cid / f"{t}.jpg").read_bytes()) for t in times]
                sh = app_flow.sheets(fr)
                for k, b in enumerate(sh):
                    p = work / "sheets" / f"{cid}_o{o}" / f"{k}.jpg"; p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(b)
                ent["offsets"][str(o)] = dict(times=times, n_sheets=len(sh),
                                              frames_sha256=hashlib.sha256(b"".join(b for _, b in fr)).hexdigest())
            man["clips"][cid] = ent
            print(cid, n, every, len(want), f"{time.time() - t0:.0f}s", flush=True)
    (work / "manifest.json").write_text(json.dumps(man, ensure_ascii=False, indent=1), encoding="utf-8")
    print("clips", len(man["clips"]), "skipped", man["skipped_too_long"], "overlap", ov)


if __name__ == "__main__":
    main()
