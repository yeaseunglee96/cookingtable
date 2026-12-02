"""마디 6-1: 학습에 쓸 수 있는 모든 클립의 목록을 만든다(모델 호출 없음, 영상 받지 않음).

읽는 것(모두 저장소 Git 파일, 볼륨 목록은 vol.json):
- 4-20 영상 세기 결과 video_count.json: AI100·AI200·AI300·회사 영상 265개와 빼는 이유
- 각 묶음 manifest.json: 채널 이름, 5-2 종류표
- AI100 채널: ai100_channels_oembed.json(YouTube oEmbed로 영상 ID마다 조회, 2026-11-13)
- 5-1 잠금 묶음 24클립, 5-2 새 126클립, 4-19 EPIC-KITCHENS 1인칭 40클립
- 이미 학습에 쓴 마디: 4-15(716 train_manifest 65클립, 4-22도 같은 65클립), 4-19(726 manifest_fp + 4-15 65),
  4-20 전부·절반(727 make_train727.py 규칙을 그대로 다시 계산)
python build_list.py <저장소 루트> <vol.json> <출력 clips.json>
"""
import json, pathlib, sys

R = pathlib.Path(sys.argv[1]); VOL = json.loads(pathlib.Path(sys.argv[2]).read_text(encoding="utf-8"))
ME = pathlib.Path(__file__).resolve().parent
EXP = R / "experiments/boundary_detection"
J = lambda p: json.loads((R / p).read_text(encoding="utf-8"))

vc = J("experiments/boundary_detection/20261113_S15P31E109-727_27b_bigtrain/video_count.json")
ts = J("experiments/boundary_detection/20261113_S15P31E109-727_27b_bigtrain/runs/20261113_run1/train_summary.json")
m716 = J("experiments/boundary_detection/20261112_S15P31E109-716_27b_sonnet_distill/runs/20261112_run1/train_manifest.json")["clips"]
fp = J("experiments/boundary_detection/20261113_S15P31E109-726_27b_distill_firstperson/manifest_fp.json")["clips"]
oe = json.loads((ME / "ai100_channels_oembed.json").read_text(encoding="utf-8"))
man = {b: J(f"data/{d}/manifest.json") for b, d in (("AI100", "ai_training_100_20261021"), ("AI200", "ai_training_200_20261028"),
                                                    ("AI300", "ai_training_300_20261111"), ("VAR", "ai_training_variety_20261113"),
                                                    ("LOCK2", "locked2_20261112"))}
volkeys = {k for lst in VOL.values() for k, _ in lst}


def chan_of_source(b):
    out = {}
    for s in man[b].get("sources", []):
        k = s.get("source_key") or s.get("source_identity")
        out[k] = s.get("channel")
    return out


def find_vol(*cands):
    for c in cands:
        if c in volkeys:
            return c
    return None


ch = {b: chan_of_source(b) for b in ("AI200", "AI300")}
used415 = set(m716)  # 16자리
partial = set(ts["partial_new_clips"])
use = [c for c in vc["clips"] if c["use"]]
full = {c["clip"][:16] for c in use if c["clip"][:16] not in partial}
half = set()
for b in ("AI100", "AI200", "AI300", "company"):
    ids = sorted(c["clip"] for c in use if c["bundle"] == b and c["clip"][:16] in full)
    half |= {x[:16] for x in ids[0::2]}
assert len(full) == ts["full"]["clips"] and len(half) == ts["half"]["clips"], (len(full), len(half))

company_files = [k for k, _ in VOL.get("company15/", []) if k.endswith(".mp4")]
rows = []
for c in vc["clips"]:
    cid = c["clip"]; c16 = cid[:16]; b = c["bundle"]
    yt = c.get("youtube")
    if b == "AI100":
        chname = (oe.get(yt) or {}).get("channel") if yt else None
        chkey = (oe.get(yt) or {}).get("channel_url") if yt else None
        if not yt:
            chname, chkey = "유튜브 아님(원본 출처 기록 없음)", c["group"]
        vk = find_vol(f"s15p31e109-727-27b-bigtrain/clips/{cid}.mp4", f"cooking-clips-129/90e15f32a6e3/clips/{cid}/video.mp4")
    elif b in ("AI200", "AI300"):
        chname = ch[b].get(f"youtube:{yt}") if yt else None; chkey = c["group"]
        vk = find_vol(f"s15p31e109-727-27b-bigtrain/clips/{cid}.mp4", f"s15p31e109-716-27b-sonnet-distill/clips/{cid}/video.mp4",
                      f"s15p31e109-727-27b-bigtrain/locked/clips/{cid}.mp4")
    else:
        chname, chkey = "회사 촬영 영상", "company:robotable"
        vk = next((k for k in company_files if cid[:12] in k), None)
    ex = list(c["exclude"])
    locked = None
    if "locked_channel" in ex: locked = "AI300 잠근 채널(4-20 처음 보는 채널 채점용 35클립)"
    if "team_dataset16_eval" in ex or "eval_same_original_sha" in ex: locked = "사람 라벨 채점용 영상(팀 Dataset 16편)"
    used = []
    if c16 in used415: used += ["4-15", "4-19", "4-22"]
    if c16 in half: used.append("4-20절반")
    if c16 in full: used.append("4-20전부")
    rows.append(dict(clip_sha256=cid, clip=c16, bundle=b, source_key=f"youtube:{yt}" if yt else c.get("group"), channel=chname,
                     channel_key=chkey, seconds=round(c["seconds"], 1), width=c["width"], height=c["height"], short_side=c["short_side"],
                     used_in=used, locked=locked, exclude=ex, trainable=not ex, volume_video=vk, frames_from="volume_video" if vk else None))

for c in man["VAR"]["clips"]:
    cid = c["clip_sha256"]
    rows.append(dict(clip_sha256=cid, clip=cid[:16], bundle="VAR(5-2)", source_key=c["source_key"], channel=c["channel"], channel_key=c["source_group"],
                     seconds=round(c["duration_s"], 1), width=c["width"], height=c["height"], short_side=min(c["width"], c["height"]),
                     used_in=[], locked=None, exclude=[] if min(c["width"], c["height"]) >= 720 else ["lt_720p"],
                     trainable=min(c["width"], c["height"]) >= 720, volume_video=find_vol(c["video"]), frames_from="volume_video",
                     kinds_52=c.get("kinds")))

for c in man["LOCK2"]["clips"]:
    cid = c["clip_sha256"]
    rows.append(dict(clip_sha256=cid, clip=cid[:16], bundle="LOCK2(5-1)", source_key=f"youtube:{c['source_id']}", channel=None,
                     channel_key=c["source_group"], seconds=round(c["duration_s"], 1), width=c["width"], height=c["height"],
                     short_side=min(c["width"], c["height"]), used_in=[], locked="5-1 잠금 묶음(처음 보는 채널 채점용 24클립)",
                     exclude=["locked_5-1"], trainable=False,
                     volume_video=find_vol(f"s15p31e109-564-lock2/clips/{cid}.mp4"), frames_from="volume_video"))

for k, c in fp.items():
    rows.append(dict(clip_sha256=None, clip=k, bundle="EPIC(1인칭)", source_key=f"epic-kitchens:{c['source_video']}",
                     channel=f"EPIC-KITCHENS 참가자 {c['source_video'].split('_')[0]}", channel_key=f"epic:{c['source_video'].split('_')[0]}",
                     seconds=c["seconds"], width=c["size"][0], height=c["size"][1], short_side=None, used_in=["4-19"], locked=None,
                     exclude=[], trainable=True, volume_video=None,
                     frames_from="s15p31e109-726-27b-distill-fp/train_data.tar(640x360 사진)",
                     note="원본 해상도 1920x1080(EPIC-KITCHENS-100). 1인칭 보조 자료"))

for r in rows:
    if r["volume_video"] is None and r["frames_from"] == "volume_video":
        r["frames_from"] = None; r["status"] = "미분류, 영상을 받아야 함(볼륨에 없음, LFS로만 받을 수 있음)"
    elif r["volume_video"] is None and r["frames_from"] is None:
        r["status"] = "미분류, 영상을 받아야 함(볼륨에 없음, LFS로만 받을 수 있음)"
    else:
        r["status"] = "분류 대상"

out = dict(made_by="build_list.py", n=len(rows), clips=rows)
pathlib.Path(sys.argv[3]).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
import collections
print("클립", len(rows))
for b in sorted({r["bundle"] for r in rows}):
    rs = [r for r in rows if r["bundle"] == b]
    print(b, len(rs), "학습가능", sum(r["trainable"] for r in rs), "잠금", sum(bool(r["locked"]) for r in rs),
          "분류대상", sum(r["status"] == "분류 대상" for r in rs), "채널", len({r["channel_key"] for r in rs}))
print("4-20전부", sum("4-20전부" in r["used_in"] for r in rows), "절반", sum("4-20절반" in r["used_in"] for r in rows), "4-15", sum("4-15" in r["used_in"] for r in rows))
