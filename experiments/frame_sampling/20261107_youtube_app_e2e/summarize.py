"""모든 경로의 결과를 실험 폴더 runs/<run>/<id>.json(정리본)과 runs/summary.json으로 모은다. 모델 호출 없음.

python summarize.py <work_dir>
- 정리본에는 앱 결과, 단계, Luna 판정, 단계별 시간, 호출 사용량을 넣는다(원문 응답·장면 이미지는 저장소 밖 작업 폴더에 남긴다).
- R1(rule_r1.py)을 같은 판독에 적용한 '요리 비율'도 함께 적는다(판정 바꾸기 시뮬레이션, 새 호출 없음).
"""
import json, pathlib, sys
from collections import Counter

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import rule_r1  # noqa: E402

W = pathlib.Path(sys.argv[1])
sel = {v["id"]: v for v in json.loads((HERE / "selection.json").read_text(encoding="utf-8"))["videos"] if v["status"] == "accepted"}
K = rule_r1.kitchen_set()
CONTROL = {i for i, v in sel.items() if v["dish"] in ("라면", "먹방")}
summary = {"runs": {}, "videos": {i: dict(dish=v["dish"], seconds=v["seconds"], set=v.get("set", "run1"), control=i in CONTROL,
                                          source_url=v["source_url"], keep=v["keep"], crop=v.get("crop")) for i, v in sel.items()}}
for run_dir in sorted((W / "runs").iterdir()):
    if run_dir.name.startswith("smoke"): continue
    rows = {}
    for d in sorted(run_dir.iterdir()):
        if d.name not in sel or not (d / "app_outcome.json").exists(): continue
        s = json.loads((d / "server.json").read_text(encoding="utf-8"))
        o = json.loads((d / "app_outcome.json").read_text(encoding="utf-8"))
        if "steps_if_cooking" not in o:   # re-run the app's own judge (no model call) to get the R1 simulation field
            import shutil, subprocess
            subprocess.run([shutil.which("npx.cmd") or "npx", "-y", "tsx@4.20.6", str(HERE / "judge.ts"), str(d.resolve() / "server.json"),
                            str(d.resolve() / "app_outcome.json")], cwd=HERE.parents[2] / "apps/cooking_app", capture_output=True)
            o = json.loads((d / "app_outcome.json").read_text(encoding="utf-8"))
        if True:   # proposed judgement R1+R2+R3 (judge_proposed.ts, no model call) — always recomputed so a rule change applies
            import shutil, subprocess
            subprocess.run([shutil.which("npx.cmd") or "npx", "-y", "tsx@4.20.6", str(HERE / "judge_proposed.ts"), str(d.resolve() / "server.json"),
                            str(d.resolve() / "proposed_outcome.json")], cwd=HERE.parents[2] / "apps/cooking_app", capture_output=True)
        po = json.loads((d / "proposed_outcome.json").read_text(encoding="utf-8")) if (d / "proposed_outcome.json").exists() else {}
        j = json.loads((d / "luna_judge.json").read_text(encoding="utf-8")) if (d / "luna_judge.json").exists() else {}
        oc = o["outcome"]; ans = j.get("answer") or {}
        verdicts = [x.get("verdict") for x in ans.get("steps", [])]
        app_share, r1_share = rule_r1.shares(s.get("readings", []), K)
        row = dict(
            outcome=oc["kind"], why=oc.get("why"), cooking_share=o.get("cooking_share"), r1_share=r1_share,
            r1_outcome=("not_cooking" if r1_share < 0.1 else "steps" if (o.get("steps_if_cooking") or {}).get("ok") else "unread"),
            r1_steps=len((o.get("steps_if_cooking") or {}).get("steps", [])), r1_reason=(o.get("steps_if_cooking") or {}).get("reason"),
            proposed=dict(outcome=(po.get("outcome") or {}).get("kind"), rule=(po.get("outcome") or {}).get("rule"),
                          steps=[dict(start=x["start"], end=x["end"], label=x["label"]) for x in (po.get("outcome") or {}).get("steps", [])],
                          eat_share=po.get("eat_share"), cooking_share_r1=po.get("cooking_share_r1")),
            steps=[dict(start=x["start"], end=x["end"], label=x["label"], key=x.get("key")) for x in oc.get("steps", [])],
            raw_recipe=s.get("recipe"), ko=s.get("ko"), sent=s.get("sent"), readings=len(s.get("readings", [])),
            verbs=dict(Counter(r.get("verb") for r in s.get("readings", [])).most_common(6)),
            luna=dict(Counter(verdicts)), luna_steps=ans.get("steps"), luna_missed=ans.get("missed"), luna_usage=j.get("usage"), luna_wall_s=j.get("wall_s"),
            timing_s=s.get("timing_s"), reader=s.get("reader"),
            calls=[dict(stage=c["stage"], wall_s=c["wall_s"], status=c.get("status"), actual_models=c.get("actual_models"), usage=c.get("usage"),
                        cli_reported_cost_usd=c.get("cost_usd_reported")) for c in s.get("calls", [])])
        rows[d.name] = row
        out = HERE / "runs" / run_dir.name; out.mkdir(parents=True, exist_ok=True)
        (out / f"{d.name}.json").write_text(json.dumps(row, ensure_ascii=False, indent=1), encoding="utf-8")
    summary["runs"][run_dir.name] = rows
(HERE / "runs").mkdir(exist_ok=True)
(HERE / "runs" / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")

# console table
order = list(sel)
print("run".ljust(16), " ".join(f"{sel[i]['dish'][:5]:>7}" for i in order))
for rn, rows in summary["runs"].items():
    cells = []
    for i in order:
        r = rows.get(i)
        if not r: cells.append("-".rjust(7)); continue
        tag = {"steps": f"S{len(r['steps'])}", "not_cooking": "NC", "unread": "U"}[r["outcome"]]
        m = r["luna"].get("match", 0); t = sum(r["luna"].values())
        cells.append(f"{tag}{'' if not t else f' {m}/{t}'}".rjust(7))
    print(rn.ljust(16), " ".join(cells))
