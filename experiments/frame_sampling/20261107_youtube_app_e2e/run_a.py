"""경로 A(현재 앱, Sonnet) 실행 + Luna 내용 확인. python run_a.py <work_dir> <run_id> [id ...]
selection.json의 채택 클립마다 app_pipeline.run → judge_luna. 이미 끝난 클립(app_outcome.json 있음)은 건너뛴다.
결과: <work_dir>/runs/<run_id>/<id>/ (저장소 밖. 정리본은 summarize.py가 실험 폴더 runs/에 쓴다)
"""
import json, pathlib, sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))   # python -I does not add the script folder
import app_pipeline, judge_luna  # noqa: E402
W, RUN = pathlib.Path(sys.argv[1]), sys.argv[2]
only = set(sys.argv[3:])
sel = [v for v in json.loads((HERE / "selection.json").read_text(encoding="utf-8"))["videos"] if v["status"] == "accepted"]
for v in sel:
    if only and v["id"] not in only: continue
    out = W / "runs" / RUN / v["id"]; clip = W / "clips" / f"{v['id']}.mp4"
    if not (out / "app_outcome.json").exists():
        r = app_pipeline.run(clip, v["dish"], out)
        print(v["id"], r.get("ok"), r.get("reason"), r.get("timing_s"), flush=True)
    if not (out / "luna_judge.json").exists():
        judge_luna.main(out, clip)
