"""경로 B(478 계획): Runpod 2B 판독 → 앱 서버의 묶기·한국어 이름(Sonnet) → 앱 판정 → Luna 내용 확인.

python run_b.py <pod_out_dir> <work_dir> <model base|lora> <arm raw|mapped>
- raw    : 2B 낱말을 그대로 앱 verb 칸에 넣는다(478 계획을 그대로 붙인 경우).
- mapped : 2B 낱말을 앱 판독 어휘 38개로 바꾼다. 표(VERB_MAP)는 이 클립들의 2B 결과를 보기 전(2026-11-07 pod 실행 중)에 썼다.
desc 칸은 2B의 state(없으면 "verb object")를 쓴다. 형식 실패 프레임은 판독 없음으로 빼고(앱 MIN_READ 규칙이 본다),
not_visible은 "none"으로 둔다. 묶기·한국어 호출은 app_pipeline과 같은 지시문·모델·CLI 방식이다.
"""
import json, pathlib, re, subprocess, sys, time, shutil

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import app_pipeline as ap  # noqa: E402
import judge_luna  # noqa: E402

VOCAB = ["cut", "peel", "tear", "grate", "stir", "mix", "whisk", "knead", "mash", "press_food", "flip", "coat", "season", "add", "pour",
         "wash_food", "soak", "drain", "reach", "grasp", "lift", "carry", "place", "transfer", "arrange", "hold", "open", "close",
         "wipe", "wash_tool", "lid", "faucet", "heat", "discard", "inspect", "idle", "none", "other"]
# first matching pattern wins; patterns look at the whole lowercase verb phrase
VERB_MAP = [
    (r"\b(slic|chop|dic|minc|cut|julienn|halv|trim|score)", "cut"), (r"\bpeel", "peel"), (r"\b(tear|rip|shred by hand)", "tear"),
    (r"\b(grat|shred|zest)", "grate"), (r"\b(whisk|beat)", "whisk"), (r"\bknead", "knead"), (r"\b(mash|crush)", "mash"),
    (r"\b(press|flatten|roll|squeez|shape|form)", "press_food"), (r"\b(flip|turn over|toss)", "flip"),
    (r"\b(coat|spread|brush|dip|bread|dredg|glaz)", "coat"), (r"\b(season|sprinkl|salt|pepper)", "season"),
    (r"\b(pour|drizzl)", "pour"), (r"\b(add|put in|drop in|crack|break egg|insert)", "add"), (r"\b(stir|saut|scrambl|swirl)", "stir"),
    (r"\b(mix|combin|fold|blend|toss together)", "mix"), (r"\b(rins|wash (food|veg|rice))", "wash_food"), (r"\bsoak", "soak"),
    (r"\b(drain|strain)", "drain"), (r"\b(wash|scrub)", "wash_tool"), (r"\b(wip|clean)", "wipe"), (r"\blid\b|\bcover", "lid"),
    (r"\b(tap|faucet)", "faucet"), (r"\b(heat|turn on|ignit|light|adjust (the )?(heat|flame|burner))", "heat"),
    (r"\b(discard|throw|trash)", "discard"), (r"\b(serv|plat|transfer|scoop|ladl|dish out)", "transfer"), (r"\b(arrang|layer|line)", "arrange"),
    (r"\breach", "reach"), (r"\b(grab|pick|take|grasp)", "grasp"), (r"\b(lift|rais)", "lift"), (r"\bcarr", "carry"),
    (r"\b(place|put down|set down|put)", "place"), (r"\bhold", "hold"), (r"\b(open|unwrap|unscrew)", "open"), (r"\bclos", "close"),
    (r"\b(inspect|check|look|show|examin|present|display)", "inspect"),
    (r"\b(cook|simmer|boil|fry|fri|sizzl|bak|grill|roast|steam|melt|wait|rest)", "idle"),   # food cooking untouched = idle (v4f note)
    (r"\b(eat|tast|bite|chew|drink|sip|slurp)", "other"),
]


def map_verb(v: str) -> str:
    v = (v or "").lower().strip()
    if not v or v in ("none", "nothing", "no action"): return "none"
    if v in VOCAB: return v
    for pat, out in VERB_MAP:
        if re.search(pat, v): return out
    return "other"


def readings(rows: list[dict], arm: str) -> list[dict]:
    out = []
    for r in rows:
        if r.get("visibility") == "failed": continue       # format failure: no reading for this frame
        v = r.get("verb", "")
        if r.get("visibility") == "not_visible" and not v: v = "none"
        verb = map_verb(v) if arm == "mapped" else (v or "none")
        desc = r.get("state") or f"{r.get('verb', '')} {r.get('object', '')}".strip()
        out.append(dict(t=int(r["t"]), verb=verb, object=str(r.get("object", "")).lower(), desc=desc, raw_verb=r.get("verb", "")))
    return sorted(out, key=lambda x: x["t"])


def main(pod_out, work, model, arm):
    pod_out, work = pathlib.Path(pod_out), pathlib.Path(work)
    sel = [v for v in json.loads((HERE / "selection.json").read_text(encoding="utf-8"))["videos"] if v["status"] == "accepted"]
    res = [json.loads(l) for l in (pod_out / f"{model}.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    summ = json.loads((pod_out / "summary.json").read_text(encoding="utf-8"))
    lean, recipe, ko = ap.res("lean_instructions.txt").strip(), ap.res("prompt_recipe.txt"), ap.res("prompt_ko.txt")
    for v in sel:
        if v["id"] not in summ["per_clip"][model]: continue   # not in this pod run's frozen input set (D8)
        out = work / "runs" / f"b_{model}_{arm}" / v["id"]; wk = out / "work"; wk.mkdir(parents=True, exist_ok=True)
        if (out / "app_outcome.json").exists() and (out / "luna_judge.json").exists(): continue
        rows = [r for w in res if w["clip"] == v["id"] for r in w["rows"]]
        n, every = v["seconds"], 3
        rd = readings(rows, arm)
        pc = summ["per_clip"][model][v["id"]]
        timing = {"pod_read_one_video": round(pc["first_pass_s"] + pc["retry_s"], 2)}
        result = dict(video=v["id"], dish=v["dish"], seconds=n, every=every, sent=len(range(0, n, every)), readings=rd, calls=[], timing_s=timing,
                      reader=dict(model="Qwen/Qwen3.5-2B", revision="15852e8c", adapter="494 ckpt_ep2" if model == "lora" else None,
                                  windows=pc["windows"], failed_final=pc["failed_final"], gpu=summ.get("gpu")))
        if len(rd) < result["sent"] // 2:
            result.update(ok=False, reason="unread", recipe=[], ko=[])
        else:
            t1 = time.time()
            st, rec = ap.ask(lean + "\n\n" + recipe.replace("{LOG}", ap.log_text(rd, n, every)).replace("{N}", str(n)), "recipe", wk)
            result["calls"].append(rec); timing["recipe_call"] = round(time.time() - t1, 2)
            steps = [s for s in (st or {}).get("steps", []) if isinstance(s, dict)]
            names = []
            if steps:
                lines = "\n".join(f"{i + 1}. {s.get('step', '')}" for i, s in enumerate(steps))
                t1 = time.time()
                k, rec = ap.ask(lean + "\n\n" + ko.replace("{DISH}", v["dish"]).replace("{LINES}", lines), "ko", wk)
                result["calls"].append(rec); timing["ko_call"] = round(time.time() - t1, 2)
                if k and len(k.get("ko", [])) == len(steps): names = [str(x) for x in k["ko"]]
            result.update(ok=bool(steps), reason="" if steps else "empty", recipe=steps, ko=names)
        timing["server_total_without_read"] = round(sum(x for k2, x in timing.items() if k2.endswith("_call")), 2)
        (out / "server.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
        p = subprocess.run([shutil.which("npx.cmd") or "npx", "-y", "tsx@4.20.6", str(HERE / "judge.ts"), str(out.resolve() / "server.json"),
                            str(out.resolve() / "app_outcome.json")], cwd=ap.REPO / "apps/cooking_app", capture_output=True, text=True, encoding="utf-8")
        if p.returncode: (out / "judge.error.txt").write_text(p.stdout + p.stderr, encoding="utf-8")
        judge_luna.main(out, work / "clips" / f"{v['id']}.mp4")
        print(v["id"], model, arm, json.loads((out / "app_outcome.json").read_text(encoding="utf-8"))["outcome"].get("kind"), flush=True)


if __name__ == "__main__":
    main(*sys.argv[1:5])
