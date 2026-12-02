"""2B 추가 학습 자료(모델 호출 없음, 추가 등록 8). EK100 학습 구간 105개(375 train_manifest, 시험 58편과 원본 겹침 없음).

python make_train_ek.py → pod/train_ek_luna.json, pod/train_ek_human.json, pod/train_ek_frames.txt
- 창: 3초 간격 8장, 겹침 없이(0·24·48…초 시작, 끝까지 8장이 있는 창만).
- ek_luna: 목표 = Luna 120장 1초 v4f 라벨(runs/luna_train_b120)의 그 초 행. 435 day9 변환 규칙 그대로:
  verb none → verb "none"·object ""·visibility "not_visible", 그 밖은 소문자·공백 정리·"observed", state 비움.
  보류(손실 제외): 그 초 라벨 없음, verb 비었음, 1초 깜빡임(앞뒤 초가 같고 가운데만 다름).
- ek_human: 목표 = EK100 공식 주석(verb, noun) 중 그 초를 덮는 구간(여럿이면 가장 늦게 시작한 것).
  덮는 구간이 없으면 보류. visibility "observed", state 비움.
"""
import json, pathlib, re, sys

HERE = pathlib.Path(__file__).resolve().parent
B = HERE.parent
sys.path.insert(0, str(B / "20261101_S15P31E109-369_ek100_luna_seg"))
from ek_eval import annotations  # noqa: E402

TRAIN = [json.loads(l) for l in (B / "20261102_S15P31E109-375_s1_strength" / "train_manifest.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
MORE = HERE / "train_more_manifest.jsonl"   # 6사이클: fetch_more.py로 더 받은 구간(Luna 라벨이 있는 것만 쓴다)
if MORE.exists():
    TRAIN += [r for r in (json.loads(l) for l in MORE.read_text(encoding="utf-8").splitlines() if l.strip()) if r.get("ok")]
LUNA = HERE / "runs" / "luna_train_b120"


def norm(x):
    return re.sub(r"\s+", " ", str(x or "").strip().lower())


def luna_row(r, i):
    verb, obj = norm(r.get("verb")), norm(r.get("object"))
    if verb == "none":
        return {"id": i + 1, "verb": "none", "object": "", "state": "", "visibility": "not_visible"}
    return {"id": i + 1, "verb": verb, "object": obj, "state": "", "visibility": "observed"}


EVERY = int(sys.argv[1]) if len(sys.argv) > 1 else 3   # 7사이클: 1이면 1초 간격 8장 창(Luna 1초 라벨을 그대로 목표로)


def windows(n):
    ts = list(range(0, n, EVERY))
    return [ts[i:i + 8] for i in range(0, len(ts) - 7, 8)]


def main():
    ann = annotations(sorted({x["video_id"] for x in TRAIN}))
    out_l, out_h, frames = [], [], set()
    stats = dict(clips=0, luna_missing=0, luna_hold=0, human_hold=0, rows=0)
    for x in TRAIN:
        cid, s0, dur = x["clip_id"], x["source_start_s"], int(x["dur_s"])
        p = LUNA / cid / "labels.json"
        lab = {int(r["t"]): r for r in json.loads(p.read_text(encoding="utf-8"))} if p.exists() else {}
        if not lab:
            stats["luna_missing"] += 1
            if x in TRAIN[105:]:
                continue   # 새 구간은 Luna 라벨이 생긴 것만
        acts = ann.get(x["video_id"], [])
        stats["clips"] += 1
        for ts in windows(dur):
            frames.update((cid, t) for t in ts)
            if lab:
                tgt, hold = [], []
                for i, t in enumerate(ts):
                    r = lab.get(t)
                    flick = r is not None and t - 1 in lab and t + 1 in lab and \
                        (norm(lab[t - 1].get("verb")), norm(lab[t - 1].get("object"))) == (norm(lab[t + 1].get("verb")), norm(lab[t + 1].get("object"))) != (norm(r.get("verb")), norm(r.get("object")))
                    h = r is None or not norm(r.get("verb")) or flick
                    tgt.append(luna_row(r or {}, i) if not h else {"id": i + 1, "verb": "none", "object": "", "state": "", "visibility": "not_visible"})
                    hold.append(bool(h)); stats["luna_hold"] += int(h)
                out_l.append(dict(clip=cid, ts=ts, target=tgt, hold=hold, every=EVERY))
            tgt, hold = [], []
            for i, t in enumerate(ts):
                cov = [a for a in acts if a["start"] <= s0 + t < a["stop"]]
                if cov:
                    a = max(cov, key=lambda a: a["start"])
                    tgt.append({"id": i + 1, "verb": norm(a["verb"]), "object": norm(a["noun"]).replace(":", " "), "state": "", "visibility": "observed"}); hold.append(False)
                else:
                    tgt.append({"id": i + 1, "verb": "none", "object": "", "state": "", "visibility": "not_visible"}); hold.append(True); stats["human_hold"] += 1
            out_h.append(dict(clip=cid, ts=ts, target=tgt, hold=hold))
            stats["rows"] += 8
    sfx = "" if EVERY == 3 else f"_e{EVERY}"
    if EVERY != 3:
        (HERE / "pod" / f"train_ek_luna{sfx}.json").write_text(json.dumps(dict(windows=out_l), ensure_ascii=False), encoding="utf-8")
        (HERE / "pod" / f"train_ek_frames{sfx}.txt").write_text("\n".join(f"{c}/{t:05d}.jpg" for c, t in sorted(frames)) + "\n", encoding="utf-8")
        print(json.dumps(dict(stats, windows_luna=len(out_l), frames=len(frames)), indent=1)); return
    (HERE / "pod" / "train_ek_luna.json").write_text(json.dumps(dict(windows=out_l), ensure_ascii=False), encoding="utf-8")
    (HERE / "pod" / "train_ek_human.json").write_text(json.dumps(dict(windows=out_h), ensure_ascii=False), encoding="utf-8")
    (HERE / "pod" / "train_ek_frames.txt").write_text("\n".join(f"{c}/{t:05d}.jpg" for c, t in sorted(frames)) + "\n", encoding="utf-8")
    stats.update(windows_luna=len(out_l), windows_human=len(out_h), frames=len(frames))
    print(json.dumps(stats, indent=1))
    (HERE / "runs" / "train_ek_stats.json").write_text(json.dumps(stats, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
