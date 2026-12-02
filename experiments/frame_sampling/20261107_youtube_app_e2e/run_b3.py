"""Runpod 3차(D16) 2B 판독 → 서버 묶기·이름 → 앱 판정 → 제안 판정 → Luna. run_b.py와 같은 처리, 입력 목록만 run3.

python run_b3.py <pod_out_dir> <work_dir> <arm>      (arm: base_orig | base_eat | lora_orig | lora_eat | base_neutral | base_neutral_eat)
2B 낱말은 run_b.VERB_MAP으로 앱 어휘로 바꾼다(D8 mapped와 같음). 결과: <work_dir>/runs/b3_<arm>/<id>/
시간: pod는 묶음으로 읽어 영상별 지연이 없다. 묶음 시간을 영상 길이 비율로 나눈 값을 'pod_read_share'로 적는다(추정).
"""
import json, pathlib, shutil, subprocess, sys, time

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import app_pipeline as ap  # noqa: E402
import judge_luna  # noqa: E402
from run_b import readings  # noqa: E402

REPO_MAIN = pathlib.Path(r"C:/Users/rlead/Desktop/git/robotable_hj_workspace/S15P31E109")


def main(pod_out, work, arm):
    pod_out, work = pathlib.Path(pod_out), pathlib.Path(work)
    mf = pod_out / "frames_manifest_effective.json"   # seconds trimmed on the pod to the frames that exist
    man = json.loads((mf if mf.exists() else HERE / "pod" / "frames_manifest_run3.json").read_text(encoding="utf-8"))["clips"]
    sel = {v["id"]: v for v in json.loads((HERE / "selection.json").read_text(encoding="utf-8"))["videos"] if v["status"] == "accepted"}
    summ = json.loads((pod_out / "summary.json").read_text(encoding="utf-8"))["runs"][arm]
    res = [json.loads(l) for l in (pod_out / f"{arm}.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    lean, recipe, ko = ap.res("lean_instructions.txt").strip(), ap.res("prompt_recipe.txt"), ap.res("prompt_ko.txt")
    shard = (lambda s: (int(s.split("/")[0]), int(s.split("/")[1])))(sys.argv[4]) if len(sys.argv) > 4 else (0, 1)   # "i/n": this process takes every n-th clip
    for k, cid in enumerate(sorted({w["clip"] for w in res})):
        if k % shard[1] != shard[0]: continue
        m = man[cid]; out = work / "runs" / f"b3_{arm}" / cid; wk = out / "work"; wk.mkdir(parents=True, exist_ok=True)
        if (out / "luna_judge.json").exists(): continue
        dish = sel[cid]["dish"] if cid in sel else m.get("dish", "unknown")
        rows = [r for w in res if w["clip"] == cid for r in w["rows"]]
        n, every = m["seconds"], 3
        rd = readings(rows, "mapped")
        timing = {"pod_read_share": round(summ["first_pass_s"] * n / summ["video_s"], 2)}
        result = dict(video=cid, dish=dish, seconds=n, every=every, sent=len(range(0, n, every)), readings=rd, calls=[], timing_s=timing,
                      reader=dict(model="Qwen/Qwen3.5-2B", adapter="494 ckpt_ep2" if arm.startswith("lora") else None, prompt=arm.split("_", 1)[1]))
        if len(rd) < result["sent"] // 2:
            result.update(ok=False, reason="unread", recipe=[], ko=[])
        else:
            t1 = time.time()
            st, rec = ap.ask(lean + "\n\n" + recipe.replace("{LOG}", ap.log_text(rd, n, every)).replace("{N}", str(n)), "recipe", wk)
            result["calls"].append(rec); timing["recipe_call"] = round(time.time() - t1, 2)
            steps = [s for s in (st or {}).get("steps", []) if isinstance(s, dict)]; names = []
            if steps:
                lines = "\n".join(f"{i + 1}. {s.get('step', '')}" for i, s in enumerate(steps))
                t1 = time.time(); k, rec = ap.ask(lean + "\n\n" + ko.replace("{DISH}", dish).replace("{LINES}", lines), "ko", wk)
                result["calls"].append(rec); timing["ko_call"] = round(time.time() - t1, 2)
                if k and len(k.get("ko", [])) == len(steps): names = [str(x) for x in k["ko"]]
            result.update(ok=bool(steps), reason="" if steps else "empty", recipe=steps, ko=names)
        (out / "server.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
        npx = shutil.which("npx.cmd") or "npx"
        for ts, name in (("judge.ts", "app_outcome.json"), ("judge_proposed.ts", "proposed_outcome.json")):
            subprocess.run([npx, "-y", "tsx@4.20.6", str(HERE / ts), str(out.resolve() / "server.json"), str(out.resolve() / name)],
                           cwd=ap.REPO / "apps/cooking_app", capture_output=True)
        video = (REPO_MAIN / m["repo_path"]) if m["set"] == "company" else (work / "synthetic" / f"{cid}.mp4") if m["set"] == "synthetic" else (work / "clips" / f"{cid}.mp4")
        po = json.loads((out / "proposed_outcome.json").read_text(encoding="utf-8"))
        (out / "judge_view").mkdir(exist_ok=True)
        (out / "judge_view" / "app_outcome.json").write_text(json.dumps({"outcome": po["outcome"]}, ensure_ascii=False), encoding="utf-8")
        judge_luna.main(out / "judge_view", video)   # Luna checks the steps the proposed judgement would show
        shutil.copy(out / "judge_view" / "luna_judge.json", out / "luna_judge.json")
        print(cid, arm, po["outcome"]["kind"], flush=True)


if __name__ == "__main__":
    main(*sys.argv[1:4])
