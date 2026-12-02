"""1인칭 학습 클립(EPIC-KITCHENS)을 고르고, 4-15와 같은 꼴의 사진·묶음 사진·manifest를 만든다. PC에서 돈다(모델 호출 없음).

원본: 볼륨 s15p31e109-ektrain7/train_frames_e1.tar(EPIC-KITCHENS-100 학습 구간 125클립, 1초마다 1장, 640x360, 마디 375 train_manifest에서 자른 것).
  원본 영상 파일은 볼륨에 없어 이 1초 사진을 쓴다. 클립 이름 P01_01_s1440 = 영상 P01_01의 1440초부터.
고르기(결과를 보지 않는 규칙): 채점 1인칭 7편의 원본 영상(P04_05, P05_08, P12_02, P20_01, P24_09, P26_117, P35_103)에서 자른 클립을 빼고,
  클립 이름의 SHA-256 순으로 놓아 참가자(P번호)마다 3개까지, 앞에서부터 N개(기본 40).
사진: t = o, o+every, … < n(n = 클립 사진 수 = 초), every = 앱 readEvery(n)(4-15 prep_train.read_every), o = 0·1·2(4-15와 같음).
  640x360 사진을 키우지 않고(앱 조건의 "긴 변 1280 이하"에 들어감) JPEG 품질 15로 다시 저장(앱 휴대폰 조건의 압축). 묶음 사진은 4-7 app_flow.sheets().
python prep_fp.py <e1.tar를 푼 폴더> <WORK> [N]
출력: <WORK>/frames/<id>/<t>.jpg, <WORK>/sheets/<id>_o<o>/<k>.jpg, <WORK>/manifest_fp.json(고른 목록·겹침 확인)
"""
import hashlib, io, json, pathlib, sys

from PIL import Image

ME = pathlib.Path(__file__).resolve().parent
P701 = ME.parent / "20261112_S15P31E109-701_apifree_pipeline"
sys.path.insert(0, str(P701 / "pod")); sys.path.insert(0, str(ME.parent / "20261112_S15P31E109-716_27b_sonnet_distill"))
import app_flow  # noqa: E402
from prep_train import read_every, OFFSETS  # noqa: E402

EVAL_FP = ["P04_05", "P05_08", "P12_02", "P20_01", "P24_09", "P26_117", "P35_103"]
PER_PARTICIPANT = 3


def main():
    src, work = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2]); n_want = int(sys.argv[3]) if len(sys.argv) > 3 else 40
    ev = json.loads((P701 / "from_697/labels.json").read_text(encoding="utf-8"))["videos"]
    ev_fp = sorted({v.split("_s")[0] for v in ev if not v.startswith("sha256-")})
    assert ev_fp == sorted(EVAL_FP), ev_fp
    allc = sorted(d.name for d in src.iterdir() if d.is_dir())
    cand = [c for c in allc if c.rsplit("_s", 1)[0] not in EVAL_FP]
    order = sorted(cand, key=lambda c: hashlib.sha256(c.encode()).hexdigest())
    pick, per = [], {}
    for c in order:
        p = c.split("_")[0]
        if per.get(p, 0) >= PER_PARTICIPANT:
            continue
        per[p] = per.get(p, 0) + 1; pick.append(c)
        if len(pick) == n_want:
            break
    overlap = [c for c in pick if c.rsplit("_s", 1)[0] in EVAL_FP]
    assert not overlap
    man = dict(source="volume s15p31e109-ektrain7/train_frames_e1.tar (EPIC-KITCHENS-100 train clips, 1 fps, 640x360)",
               rule=__doc__.split("\n")[3:7], eval_fp_videos=ev_fp, candidates=len(cand), excluded_eval_source=[c for c in allc if c not in cand],
               picked=pick, overlap=overlap, clips={})
    for c in pick:
        cid = "ek_" + c
        n = len(list((src / c).glob("*.jpg"))); every = read_every(n)
        ent = dict(source_clip=c, source_video=c.rsplit("_s", 1)[0], start_s=int(c.rsplit("_s", 1)[1]), seconds=n, every=every, size=None, offsets={})
        for o in OFFSETS:
            times = list(range(o, n, every)); fr = []
            for t in times:
                dst = work / "frames" / cid / f"{t}.jpg"
                if not dst.exists():
                    im = Image.open(src / c / f"{t:05d}.jpg").convert("RGB")
                    b = io.BytesIO(); im.save(b, format="JPEG", quality=15); dst.parent.mkdir(parents=True, exist_ok=True); dst.write_bytes(b.getvalue())
                    ent["size"] = list(im.size)
                fr.append((t, dst.read_bytes()))
            sh = app_flow.sheets(fr)
            for k, b in enumerate(sh):
                p = work / "sheets" / f"{cid}_o{o}" / f"{k}.jpg"; p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(b)
            ent["offsets"][str(o)] = dict(times=times, n_sheets=len(sh), frames_sha256=hashlib.sha256(b"".join(b for _, b in fr)).hexdigest())
        man["clips"][cid] = ent
        print(cid, n, every, {o: ent["offsets"][str(o)]["n_sheets"] for o in OFFSETS}, flush=True)
    (work / "manifest_fp.json").write_text(json.dumps(man, ensure_ascii=False, indent=1), encoding="utf-8")
    print("picked", len(pick), "participants", len(per), "candidates", len(cand), "excluded", len(man["excluded_eval_source"]))


if __name__ == "__main__":
    main()
