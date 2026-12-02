"""학습 영상 목록을 만든다(모델 호출 없음). 마디 4-14, S15P31E109-714.

python make_train_list.py → pod/train_clips.json, train_overlap_check.json
- 대상: data/ai_training_300_20261111/manifest.json의 클립 100개 중 잠근 채널 5개(장부 TREE.md "잠근 채널 목록", 클립 35개)를 뺀 65개 전부.
- 사진 시각: 앱과 같이 t = 0, 3, 6, … < 길이(정수 초), 최대 160장(앞에서부터).
- 겹침 확인: 채점용 23편(pod/selection.json)의 영상 이름·OID와, 학습 클립의 clip_sha256·original_sha256·source_key를 견준다.
"""
import json, pathlib

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parents[2]
LOCKED = ["youtube-channel:UCSIWoc8-UscfFmL6ghael-w", "youtube-channel:UCksHBBf3u4_Ii75Wh5k4gVA", "youtube-channel:UCMSz4sDhxu5e5_7ckP-YTRQ",
          "youtube-channel:UCdu-tXLlcOAsCOq9RpwHn6Q", "youtube-channel:UCiJpgco60y7kUznrbQ2PeTg"]


def main():
    man = json.loads((REPO / "data/ai_training_300_20261111/manifest.json").read_text(encoding="utf-8"))
    src = {s["source_key"]: s for s in man["sources"]}
    sel = json.loads((HERE / "pod/selection.json").read_text(encoding="utf-8"))["clips"]
    hold_ids = {c["clip"] for c in sel}
    hold_sha = {c["oid"].split(":")[-1] for c in sel if c.get("oid")} | {c["clip"].replace("sha256-", "") for c in sel}
    clips, overlap = [], []
    for c in man["clips"]:
        if c["source_group"] in LOCKED:
            continue
        keys = {c["clip_sha256"], c["original_sha256"], c["source_key"], c["source_key"].split(":")[-1]}
        hit = [k for k in keys if k in hold_ids or any(k.startswith(h) or h.startswith(k) for h in hold_sha if len(h) >= 12 and len(k) >= 12)]
        if hit:
            overlap.append(dict(clip=c["clip_sha256"], hit=hit))
        n = int(c["duration_s"])
        times = list(range(0, n, 3))[:160]
        vid = c["source_key"].split(":")[-1]
        clips.append(dict(clip="c" + c["clip_sha256"][:12], clip_sha256=c["clip_sha256"], source_key=c["source_key"], source_group=c["source_group"],
                          source_volume=f"s15p31e109-559-ai300/sources/{vid}.mp4", original_sha256=c["original_sha256"],
                          keep_start=float(c["original_keep"][0]), crop_xywh=c["crop_xywh"], duration_s=c["duration_s"], times=times, dish=c.get("dish")))
    assert not overlap, overlap
    assert len({c["clip"] for c in clips}) == len(clips)
    (HERE / "pod/train_clips.json").write_text(json.dumps(dict(rule=__doc__, clips=clips), ensure_ascii=False, indent=1), encoding="utf-8")
    rep = dict(train_clips=len(clips), train_frames=sum(len(c["times"]) for c in clips), channels=len({c["source_group"] for c in clips}),
               locked_channels_excluded=LOCKED, holdout_videos=len(sel), overlap=overlap,
               checked_keys="clip_sha256, original_sha256, source_key(YouTube ID) vs holdout clip names and LFS OIDs (prefix match >=12 hex)")
    (HERE / "train_overlap_check.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(rep, ensure_ascii=False))


if __name__ == "__main__":
    main()
