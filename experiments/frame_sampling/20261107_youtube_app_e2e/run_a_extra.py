"""경로 A(현재 앱, Sonnet)를 회사 원본 15편·합성 3편에 돌린다(D16 P2). python run_a_extra.py <work_dir> [id ...]
입력 목록은 pod/frames_manifest_run3.json(set company / synthetic). 회사 원본은 메인 작업 폴더의 LFS 원본을 그대로 읽는다.
결과: <work_dir>/runs/a_sonnet_extra/<id>/ , 이미 끝난 것은 건너뛴다.
"""
import json, pathlib, sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import app_pipeline, judge_luna  # noqa: E402

W = pathlib.Path(sys.argv[1]); only = set(sys.argv[2:])
REPO_MAIN = pathlib.Path(r"C:/Users/rlead/Desktop/git/robotable_hj_workspace/S15P31E109")
man = json.loads((HERE / "pod" / "frames_manifest_run3.json").read_text(encoding="utf-8"))["clips"]
for cid, m in man.items():
    if m["set"] not in ("company", "synthetic") or (only and cid not in only): continue
    video = REPO_MAIN / m["repo_path"] if m["set"] == "company" else W / "synthetic" / f"{cid}.mp4"
    out = W / "runs" / "a_sonnet_extra" / cid
    if not (out / "app_outcome.json").exists():
        r = app_pipeline.run(video, m.get("dish", "unknown"), out)
        print(cid, r.get("ok"), r.get("reason"), r.get("timing_s"), flush=True)
    if not (out / "luna_judge.json").exists():
        judge_luna.main(out, video)
