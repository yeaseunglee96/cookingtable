"""마디 4-20: 학습에 더할 수 있는 영상을 센다(모델 호출 없음). 저장소 Git에 있는 목록 파일만 읽는다(영상은 받지 않음).

묶음: AI100(data/ai_training_100_20261021), AI200(data/ai_training_200_20261028), 회사가 준 영상 15편(Dataset/Robotable_given_answers/keys.csv).
4-15가 이미 쓴 AI300 65클립은 표에 함께 적되 다시 만들지 않는다.
빼는 것(PREREG 1절):
  ① 채점용 사람 라벨 23편(팀 Dataset 16편 + 공개 1인칭 7편)과 같은 원본: 클립·원본 SHA-256 앞 12자리, 원본 YouTube 영상 ID, 부모 원본 OID로 대조
  ② 팀 Dataset/manifest.csv의 16편 자체(채점용)
  ③ 잠근 채널: AI300 잠근 채널 5개, 잠금 묶음 2(data/locked2_20261112)의 채널 7개
  ④ 회사 영상 가운데 최종 평가용으로 따로 둔 것(표시 칸을 찾아 적는다)
  ⑤ 해상도: 짧은 변(가로 영상이면 세로) 720 미만(사용자 지시 2026-11-13 06:15)
  ⑥ 앱이 읽지 않는 길이(readEvery > 12, 즉 n > 1,920초)
python count_videos.py <저장소 루트> <출력 json>
"""
import csv, io, json, math, pathlib, subprocess, sys

LOCKED300 = {"youtube-channel:UCSIWoc8-UscfFmL6ghael-w", "youtube-channel:UCksHBBf3u4_Ii75Wh5k4gVA", "youtube-channel:UCMSz4sDhxu5e5_7ckP-YTRQ",
             "youtube-channel:UCdu-tXLlcOAsCOq9RpwHn6Q", "youtube-channel:UCiJpgco60y7kUznrbQ2PeTg"}


def show(root, path):
    return subprocess.run(["git", "-C", str(root), "show", f"HEAD:{path}"], capture_output=True, check=True).stdout.decode("utf-8-sig")


def yid(url):
    url = url or ""
    if "watch?v=" in url:
        return url.split("watch?v=")[1].split("&")[0]
    return None


def read_every(n):
    e = max(3, math.ceil(n / 160 / 3) * 3)
    return e if e <= 12 else 0


def main():
    root, outp = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
    labels = json.loads(show(root, "experiments/boundary_detection/20261112_S15P31E109-701_apifree_pipeline/from_697/labels.json"))["videos"]
    ev12 = {v.split("-", 1)[1] for v in labels if v.startswith("sha256-")}
    ds = list(csv.DictReader(io.StringIO(show(root, "Dataset/manifest.csv"))))
    vm = list(csv.DictReader(io.StringIO(show(root, "video/manifest.csv"))))
    vm_by12 = {r["oid"].split(":")[1][:12]: r for r in vm}
    # 채점과 같은 원본으로 볼 식별값: 23편(16편 SHA 앞 12자리), Dataset 16편의 OID·부모 OID·YouTube ID
    ban12 = set(ev12) | {r["oid"].split(":")[1][:12] for r in ds}
    ban12 |= {r["parent_oid"].split(":")[1][:12] for r in ds if r.get("parent_oid")}
    ban_yt = {yid(r["source_url"]) for r in ds} - {None}
    for v in ev12:
        r = vm_by12.get(v)
        if r:
            ban_yt.add(yid(r["source_url"]))
            if r.get("parent_oid"):
                ban12.add(r["parent_oid"].split(":")[1][:12])
    ban_yt.discard(None)
    lock2 = json.loads(show(root, "data/locked2_20261112/manifest.json"))
    lock2_groups = {c.get("source_group") or c.get("channel") for c in lock2["clips"]}
    lock2_yt = {yid(c.get("source_url")) for c in lock2["clips"]} - {None}
    locked = LOCKED300 | lock2_groups
    out = dict(rule=__doc__, eval_sha12=sorted(ev12), banned_sha12=sorted(ban12), banned_youtube=sorted(ban_yt), locked_groups=sorted(locked),
               bundles={}, clips=[])

    def add(bundle, cid, orig, group, url, dur, w, h, video, extra=None):
        why = []
        if cid[:12] in ban12 or (orig or "")[:12] in ban12:
            why.append("eval_same_original_sha")
        if yid(url) in ban_yt:
            why.append("eval_same_youtube")
        if group in locked or yid(url) in lock2_yt:
            why.append("locked_channel")
        short = min(w, h) if w and h else None
        if short is None:
            why.append("no_size")
        elif short < 720:
            why.append("lt_720p")
        if not read_every(int(dur)):
            why.append("too_long_for_app")
        e = dict(bundle=bundle, clip=cid, original=orig, group=group, youtube=yid(url), seconds=dur, width=w, height=h, short_side=short,
                 video=video, exclude=why, use=not why)
        if extra:
            e.update(extra)
        out["clips"].append(e)

    for b, d in (("AI100", "data/ai_training_100_20261021"), ("AI200", "data/ai_training_200_20261028"), ("AI300", "data/ai_training_300_20261111")):
        m = json.loads(show(root, f"{d}/manifest.json"))
        for c in m["clips"]:
            w, h = c.get("width"), c.get("height")
            if (not w or not h) and c.get("crop_xywh"):
                w, h = c["crop_xywh"][2], c["crop_xywh"][3]
            add(b, c["clip_sha256"], c.get("original_sha256"), c.get("source_group"), c.get("source_url"), float(c["duration_s"]), w, h,
                f"{d}/{c['video']}")
    keys = list(csv.DictReader(io.StringIO(show(root, "Dataset/Robotable_given_answers/keys.csv"))))
    for k in keys:
        r = vm_by12.get(k["oid"].split(":")[1][:12])
        sha = k["oid"].split(":")[1]
        extra = dict(company_sheet=k["sheet_name"], in_dataset=k["in_dataset"])
        add("company", sha, sha, "company:robotable", (r or {}).get("source_url"), float(k["video_duration_s"]),
            int(r["width"]) if r else None, int(r["height"]) if r else None, (r or {}).get("path"), extra)
        if k["in_dataset"].startswith("yes"):
            out["clips"][-1]["exclude"].insert(0, "team_dataset16_eval"); out["clips"][-1]["use"] = False
    # 4-15가 이미 쓴 AI300(잠그지 않은 65클립)은 '이미 선생 답 있음'으로 표시
    for c in out["clips"]:
        if c["bundle"] == "AI300" and c["use"]:
            c["already_taught_4_15"] = True
    for b in ("AI100", "AI200", "AI300", "company"):
        cs = [c for c in out["clips"] if c["bundle"] == b]; u = [c for c in cs if c["use"]]
        reasons = {}
        for c in cs:
            for r in c["exclude"]:
                reasons[r] = reasons.get(r, 0) + 1
        out["bundles"][b] = dict(clips=len(cs), groups=len({c["group"] for c in cs}), minutes=round(sum(c["seconds"] for c in cs) / 60, 1),
                                 ge720=sum(1 for c in cs if (c["short_side"] or 0) >= 720), ge1080=sum(1 for c in cs if (c["short_side"] or 0) >= 1080),
                                 lt720=sum(1 for c in cs if c["short_side"] and c["short_side"] < 720),
                                 use_clips=len(u), use_groups=len({c["group"] for c in u}), use_minutes=round(sum(c["seconds"] for c in u) / 60, 1),
                                 use_ge1080=sum(1 for c in u if c["short_side"] >= 1080), use_originals=len({c["original"] for c in u}),
                                 exclude_reasons=reasons)
    outp.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    for b, x in out["bundles"].items():
        print(b, json.dumps(x, ensure_ascii=False))


if __name__ == "__main__":
    main()
