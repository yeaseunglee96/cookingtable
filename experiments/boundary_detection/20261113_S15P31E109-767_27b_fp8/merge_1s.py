"""1초 간격 8비트 답을 편별로 한 폴더에 모은다(PREREG 4절): 포드 s1(순서대로) 답이 있으면 그것, 없으면 포드 s3의 거꾸로 순서 답, 포드 both면 그 답.
둘 다 있는 편은 두 값을 together.json에 남긴다(같은 설정 재실행의 흔들림 참고). 3초 답도 out_3s로 모은다.
python merge_1s.py"""
import json, pathlib, shutil
ME = pathlib.Path(__file__).resolve().parent; RUN = ME / "runs/20261113_run1"
src1 = [RUN / "out_s1/out_1s/seq", RUN / "out_both/out_1s/seq", RUN / "out_s3/out_1s_rev/seq"]
src3 = [RUN / "out_s3/out_3s/seq", RUN / "out_both/out_3s/seq"]
for name, srcs in (("out_1s_merged", src1), ("out_3s", src3)):
    d = RUN / name; d.mkdir(exist_ok=True); got, both = {}, {}
    for s in srcs:
        for f in sorted(s.glob("*.json")) if s.exists() else []:
            if f.stem.endswith("_phase"):
                continue
            if f.stem in got:
                both.setdefault(f.stem, [str(got[f.stem].relative_to(RUN))]).append(str(f.relative_to(RUN))); continue
            got[f.stem] = f; shutil.copy(f, d / f.name)
    (d / "_from.json").write_text(json.dumps(dict(source={k: str(v.relative_to(RUN)) for k, v in got.items()}, done_twice=both), ensure_ascii=False, indent=1), encoding="utf-8")
    print(name, len(got), "편, 두 번 돈 편", len(both))
