"""D18 요리 영상 관문: 영상 전체에서 고른 12장 → 앱 서버와 같은 판 1장 → Sonnet 1회(gate_prompt.txt). P4 채점까지.

python gate.py <work_dir>
입력 34편: pod/frames_manifest_run3.json. 장면 출처: YouTube는 남겨 둔 3초 장면(<work_dir>/report_frames/frames),
회사는 메인 작업 폴더의 LFS 원본, 합성은 <work_dir>/synthetic/*.mp4 (ffmpeg로 해당 초 한 장).
결과: <work_dir>/runs/gate/<id>/ (판·응답), 실험 폴더 runs/gate_scores.json.
"""
import json, pathlib, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from PIL import Image

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import app_pipeline as ap  # noqa: E402

W = pathlib.Path(sys.argv[1])
REPO_MAIN = pathlib.Path(r"C:/Users/rlead/Desktop/git/robotable_hj_workspace/S15P31E109")
man = json.loads((HERE / "pod" / "frames_manifest_run3.json").read_text(encoding="utf-8"))["clips"]
sel = {v["id"]: v for v in json.loads((HERE / "selection.json").read_text(encoding="utf-8"))["videos"] if v["status"] == "accepted"}
PROMPT = (HERE / "gate_prompt.txt").read_text(encoding="utf-8")
LEAN = (REPO_MAIN / "experiments/frame_sampling/20261106_S15P31E109-493_v6_recipe_split/lean_instructions_claude.txt").read_text(encoding="utf-8").strip()


def expected(cid):
    m = man[cid]
    if m["set"] == "synthetic": return "other"
    if m["set"] == "company": return "cooking"
    return "eating" if sel[cid]["dish"] in ("먹방", "라면") else "cooking"


def frame(cid, t, out):
    m = man[cid]
    if m["set"] == "youtube":
        t3 = int(round(t / 3) * 3)
        while not (W / "report_frames" / "frames" / cid / f"{t3:05d}.jpg").exists() and t3 > 0: t3 -= 3
        Image.open(W / "report_frames" / "frames" / cid / f"{t3:05d}.jpg").convert("RGB").resize((480, 270)).save(out, quality=75)
        return t3
    src = REPO_MAIN / m["repo_path"] if m["set"] == "company" else W / "synthetic" / f"{cid}.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(t), "-i", str(src), "-frames:v", "1", "-vf", "scale=480:-2", "-q:v", "4", str(out)], check=True)
    return t


def one(cid):
    out = W / "runs" / "gate" / cid; out.mkdir(parents=True, exist_ok=True)
    if (out / "gate.json").exists(): return json.loads((out / "gate.json").read_text(encoding="utf-8"))
    n = man[cid]["seconds"]
    ts = [int(n * (k + 0.5) / 12) for k in range(12)]
    t0 = time.time(); files, real = [], []
    for k, t in enumerate(ts):
        f = out / f"g{k:02d}.jpg"; real.append(frame(cid, t, f)); files.append(f)
    sheet = ap.sheets(real, files, out)
    prep = round(time.time() - t0, 2)
    prompt = LEAN + "\n\nThe image file is " + str(sheet[0]) + " ; open and look at it.\n\n" + PROMPT
    ans, rec = ap.ask(prompt, "gate", out, out)
    r = dict(id=cid, set=man[cid]["set"], expected=expected(cid), kind=(ans or {}).get("kind"), why=(ans or {}).get("why"),
             frames_s=real, prep_s=prep, call=rec)
    (out / "gate.json").write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")
    print(cid, r["expected"], "->", r["kind"], rec.get("wall_s"), "s", flush=True)
    return r


with ThreadPoolExecutor(4) as ex:
    res = list(ex.map(one, list(man)))
ok = [r for r in res if r["kind"] == r["expected"]]
cook_rejected = [r["id"] for r in res if r["expected"] == "cooking" and r["kind"] != "cooking"]
summ = dict(n=len(res), correct=len(ok), cooking_rejected=cook_rejected, wrong=[(r["id"], r["expected"], r["kind"], r["why"]) for r in res if r["kind"] != r["expected"]],
            p4_pass=len(ok) >= 33 and not cook_rejected,
            call_wall_s_median=sorted(r["call"]["wall_s"] for r in res)[len(res) // 2],
            cli_reported_cost_usd=round(sum(r["call"].get("cost_usd_reported") or 0 for r in res), 3))
(HERE / "runs" / "gate_scores.json").write_text(json.dumps(dict(summary=summ, clips=res), ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps(summ, ensure_ascii=False, indent=1))
