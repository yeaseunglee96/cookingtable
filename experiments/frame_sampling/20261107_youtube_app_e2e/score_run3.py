"""D16 P1·P2 채점(모델 호출 없음). python score_run3.py <work_dir>
묶음: YouTube 조리 8 · YouTube 먹방 8 · 회사 조리 15 · 합성 요리 아님 3.
경로: A Sonnet(a_sonnet + a_sonnet_extra), 2B 4가지(b3_<arm>; orig의 YouTube 16편은 1·2차 pod의 b_<model>_mapped를 쓴다).
판정: 현재 앱(app_outcome.json) / 제안 R1 v2+R2+R3(proposed_outcome.json, judge_proposed.ts).
결과: runs/run3_scores.json + 표 출력. 정리본은 runs/<경로>/<영상>.json.
"""
import json, pathlib, sys
from collections import Counter

HERE = pathlib.Path(__file__).resolve().parent
W = pathlib.Path(sys.argv[1])
man = json.loads((HERE / "pod" / "frames_manifest_run3.json").read_text(encoding="utf-8"))["clips"]
sel = {v["id"]: v for v in json.loads((HERE / "selection.json").read_text(encoding="utf-8"))["videos"] if v["status"] == "accepted"}


def group(cid):
    m = man[cid]
    if m["set"] == "youtube": return "yt_eat" if sel[cid]["dish"] in ("먹방", "라면") else "yt_cook"
    return "company" if m["set"] == "company" else "synthetic"


WANT = {"yt_cook": "steps", "company": "steps", "yt_eat": "not_cooking", "synthetic": "not_cooking"}
PATHS = {"A_sonnet": ["a_sonnet", "a_sonnet_extra"], "2B_base_orig": ["b_base_mapped", "b3_base_orig"], "2B_base_eat": ["b3_base_eat"],
         "2B_lora_orig": ["b_lora_mapped", "b3_lora_orig"], "2B_lora_eat": ["b3_lora_eat"],
         "2B_base_neutral": ["b3_base_neutral"], "2B_base_neutral_eat": ["b3_base_neutral_eat"], "2B_ekt1_orig": ["b3_ekt1_orig"], "2B_ekt5_orig": ["b3_ekt5_orig"], "2B_lora640_orig": ["b3_lora640_orig"], "2B_t4640_orig": ["b3_t4640_orig"], "2B_b2640_orig": ["b3_b2640_orig"], "2B_lorafp8_orig": ["b3_lorafp8_orig"], "2B_lorabf16_orig": ["b3_lorabf16_orig"]}
import shutil, subprocess
NPX = shutil.which("npx.cmd") or "npx"
for c in (W / "runs" / "a_sonnet_extra").glob("*"):   # run_a_extra writes only the current judgement: add the proposed one
    if (c / "server.json").exists() and (c / "app_outcome.json").exists() and not (c / "proposed_outcome.json").exists():
        subprocess.run([NPX, "-y", "tsx@4.20.6", str(HERE / "judge_proposed.ts"), str(c.resolve() / "server.json"), str(c.resolve() / "proposed_outcome.json")],
                       cwd=HERE.parents[2] / "apps/cooking_app", capture_output=True)
out, table = {}, []
for path, dirs in PATHS.items():
    res = {}
    for d in dirs:
        for c in (W / "runs" / d).glob("*"):
            if c.name in man and (c / "proposed_outcome.json").exists():
                now = json.loads((c / "app_outcome.json").read_text(encoding="utf-8"))["outcome"]["kind"]
                po = json.loads((c / "proposed_outcome.json").read_text(encoding="utf-8"))
                lj = json.loads((c / "luna_judge.json").read_text(encoding="utf-8")) if (c / "luna_judge.json").exists() else {}
                verd = Counter(x.get("verdict") for x in ((lj.get("answer") or {}).get("steps") or []))
                srv = json.loads((c / "server.json").read_text(encoding="utf-8"))
                res[c.name] = dict(group=group(c.name), now=now, proposed=po["outcome"]["kind"], rule=po["outcome"].get("rule"),
                                   steps=len(po["outcome"].get("steps", [])), eat_share=po.get("eat_share"), r1_share=po.get("cooking_share_r1"),
                                   luna=dict(verd), calls=len(srv.get("calls", [])))
    row = {"path": path}
    for g, want in WANT.items():
        items = [r for r in res.values() if r["group"] == g]
        row[g] = dict(n=len(items), now_ok=sum(r["now"] == want for r in items), proposed_ok=sum(r["proposed"] == want for r in items),
                      proposed_fail=[k for k, r in res.items() if r["group"] == g and r["proposed"] != want])
    lun = Counter(); [lun.update(r["luna"]) for r in res.values() if r["group"] in ("yt_cook", "company")]
    row["luna_cook"] = dict(lun)
    out[path] = dict(summary=row, clips=res); table.append(row)
(HERE / "runs" / "run3_scores.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
print(f"{'path':14} " + "  ".join(f"{g}(now→prop/n)" for g in WANT) + "  luna(cook)")
for r in table:
    print(f"{r['path']:14} " + "  ".join(f"{r[g]['now_ok']}→{r[g]['proposed_ok']}/{r[g]['n']}".ljust(len(g) + 14) for g in WANT) + f"  {r['luna_cook']}")
for r in table:
    fails = {g: r[g]["proposed_fail"] for g in WANT if r[g]["proposed_fail"]}
    if fails: print(r["path"], "proposed fails:", fails)
