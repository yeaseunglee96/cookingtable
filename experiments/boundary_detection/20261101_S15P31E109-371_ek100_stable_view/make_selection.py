"""S15P31E109-371 4단계: 사전 등록 2·3절대로 채택하고 참가자 단위로 개발·확인을 나눈다. 모델 호출 없음.

입력: fetch_manifest.jsonl(클립마다 마지막 행), camera_motion.json
출력: selection_stable_dev.json, selection_stable_test.json, selection_stable_all.json
"""
import json
import pathlib
import random

HERE = pathlib.Path(__file__).resolve().parent
CLIPS = pathlib.Path(r"C:/Users/rlead/Desktop/git/robotable_hj_workspace/local-data/ek100_stable/clips")
STILL_MIN, MIN_N, SEED = 0.40, 16, 20261104


def main():
    rows = {}
    for line in (HERE / "fetch_manifest.jsonl").read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        rows[r["clip_id"]] = r
    motion = json.loads((HERE / "camera_motion.json").read_text(encoding="utf-8"))
    ok = [c for c, r in rows.items() if r["ok"] and c in motion]
    ok.sort(key=lambda c: -motion[c]["still_frac"])
    keep = [c for c in ok if motion[c]["still_frac"] >= STILL_MIN]
    relaxed = []
    if len(keep) < MIN_N:
        relaxed = ok[len(keep):MIN_N]
        keep += relaxed
    parts = sorted({rows[c]["video_id"].split("_")[0] for c in keep})
    random.Random(SEED).shuffle(parts)
    dev_p = set(parts[: len(parts) // 2])

    def doc(name, clips):
        clips = sorted(clips)
        return dict(name=name, rule="preregistration.md 2·3절 (still_frac>=0.40, 부족하면 위에서 16개, 참가자 단위 seed 20261104)",
                    videos=clips, paths={c: str(CLIPS / f"{c}.mp4") for c in clips},
                    clips={c: dict(video_id=rows[c]["video_id"], start_s=rows[c]["source_start_s"], dur_s=rows[c]["dur_s"],
                                   sha256=rows[c]["sha256"], still_frac=motion[c]["still_frac"],
                                   big_per_min=motion[c]["big_per_min"], relaxed=c in relaxed) for c in clips})
    dev = [c for c in keep if rows[c]["video_id"].split("_")[0] in dev_p]
    test = [c for c in keep if c not in dev]
    for name, cl in (("stable_dev", dev), ("stable_test", test), ("stable_all", keep)):
        (HERE / f"selection_{name}.json").write_text(json.dumps(doc(name, cl), ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"ok {len(ok)} / fetched {len(rows)}; kept {len(keep)} (relaxed {len(relaxed)}); participants {len(parts)}; "
          f"dev {len(dev)} test {len(test)}")


if __name__ == "__main__":
    main()
