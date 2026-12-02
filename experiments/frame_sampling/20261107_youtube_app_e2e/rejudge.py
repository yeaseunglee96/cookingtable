"""D21 보조: Luna 판정의 실행 간 흔들림을 잰다(모델 호출 = Luna 구독, 2B·Sonnet 호출 없음).
python rejudge.py <work_dir> <runs 하위 폴더 이름>  → 같은 app_outcome을 Luna에게 한 번 더 판정, <폴더>/<영상>/judge_rerun/luna_judge.json
"""
import json, pathlib, shutil, sys
from collections import Counter
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import judge_luna  # noqa: E402
REPO_MAIN = pathlib.Path(r"C:/Users/rlead/Desktop/git/robotable_hj_workspace/S15P31E109")
W, name = pathlib.Path(sys.argv[1]), sys.argv[2]
man = json.loads((HERE / "pod" / "frames_manifest_run3.json").read_text(encoding="utf-8"))["clips"]
a, b = Counter(), Counter()
for c in sorted((W / "runs" / name).iterdir()):
    jv = c / "judge_view"
    if not (jv / "app_outcome.json").exists() or c.name not in man:
        continue
    m = man[c.name]
    video = (REPO_MAIN / m["repo_path"]) if m["set"] == "company" else (W / "synthetic" / f"{c.name}.mp4") if m["set"] == "synthetic" else (W / "clips" / f"{c.name}.mp4")
    rr = c / "judge_rerun"; rr.mkdir(exist_ok=True)
    shutil.copy(jv / "app_outcome.json", rr / "app_outcome.json")
    if not (rr / "luna_judge.json").exists():
        judge_luna.main(rr, video)
    for d, cnt in ((jv, a), (rr, b)):
        j = json.loads((d / "luna_judge.json").read_text(encoding="utf-8"))
        cnt.update(x.get("verdict") for x in ((j.get("answer") or {}).get("steps") or []))
print(name, "first", dict(a), "rerun", dict(b))
(W / "runs" / name / "rejudge_summary.json").write_text(json.dumps(dict(first=a, rerun=b), ensure_ascii=False), encoding="utf-8")
