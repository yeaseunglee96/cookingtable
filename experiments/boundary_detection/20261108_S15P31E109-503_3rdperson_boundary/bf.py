"""S15P31E109-503 Breakfast 실행. 369 run_luna·375 채점기를 고치지 않고, 작업 폴더만 이 시험 전용으로 바꿔 부른다.

python bf.py frames select|confirm   # 1초 장면(원본 320×240, 키우지 않음) → local-data/breakfast_503/work/frames_1fps_640/<id>/
python bf.py emb select|confirm      # CLIP B/16 임베딩(S1)
python bf.py luna select|confirm     # Luna 1초 120장, 지시문 v4f, 앞 호출 요약 넘김(375 b120f와 같고 폭만 320)
python bf.py score select            # 선택용 곡선 → runs/score_select.json

주의: run_luna가 장면 폴더 이름을 frames_1fps_640으로 고정해 두어 그 이름을 쓰지만, 이 폴더의 장면은 320×240이다.
"""
import json, os, pathlib, subprocess, sys

HERE = pathlib.Path(__file__).resolve().parent
B = HERE.parent
W = B.parents[2] / "local-data" / "breakfast_503"
WORK = W / "work"
SEL = json.loads((HERE / "selection.json").read_text(encoding="utf-8"))["videos"]
DENS = (1, 2, 3, 4, 6, 8)
EMB = "ViT-B-16/laion2b_s34b_b88k"
RUN = {"select": "sel_b120w320_v4f", "confirm": "conf_b120w320_v4f"}


def vids(split):
    return [x for x in SEL if x["split"] == split]


def frames(split):
    for x in vids(split):
        out = WORK / "frames_1fps_640" / x["id"]
        if (out / "_done.json").exists():
            continue
        out.mkdir(parents=True, exist_ok=True)
        src = W / "videos" / "BreakfastII_15fps_qvga_sync" / x["video"].replace("\\", "/")
        subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", str(src), "-vf", "fps=1:round=near", "-q:v", "4",
                        "-start_number", "0", "-y", str(out / "%05d.jpg")], check=True)
        (out / "_done.json").write_text(json.dumps({"frames": len(list(out.glob("*.jpg")))}))
    n = sum(len(list((WORK / "frames_1fps_640" / x["id"]).glob("*.jpg"))) for x in vids(split))
    print(split, "videos", len(vids(split)), "frames", n)


def emb(split):
    import numpy as np, torch
    from PIL import Image
    sys.path.insert(0, str(B / "20261102_S15P31E109-375_s1_strength"))
    import embed
    enc, pre = embed.load(EMB)
    out = WORK / "emb" / EMB.replace("/", "_"); out.mkdir(parents=True, exist_ok=True)
    for x in vids(split):
        files = sorted((WORK / "frames_1fps_640" / x["id"]).glob("*.jpg")); feats = []
        with torch.no_grad(), torch.autocast("cuda"):
            for i in range(0, len(files), 64):
                t = torch.stack([pre(Image.open(f).convert("RGB")) for f in files[i:i + 64]]).cuda()
                feats.append(torch.nn.functional.normalize(enc(t).float(), dim=-1).cpu().numpy())
        np.save(out / f"{x['id']}.npy", np.concatenate(feats).astype(np.float32))
    print("emb", split, len(vids(split)))


def luna(split):
    sys.path.insert(0, str(B / "20261101_S15P31E109-369_ek100_luna_seg"))
    import run_luna as rl
    rl.WORK = WORK
    p = W / f"selection_{split}_ids.json"
    p.write_text(json.dumps({"videos": [x["id"] for x in vids(split)]}), encoding="utf-8")
    sys.argv = ["run_luna", "--run", RUN[split], "--selection", str(p), "--batch", "120", "--width", "320", "--every", "1",
                "--prompt", "prompt_v4f.txt", "--workers", "6", "--runs-dir", str(HERE / "runs")]
    rl.main()


def score(split):
    sys.path.insert(0, str(B / "20261102_S15P31E109-375_s1_strength"))
    import lab, run_iter as ri, scorers as sc
    lab.WORK = WORK
    lab.LUNA_RUNS["bf"] = [(f"{HERE.name}/runs", (RUN[split],))]
    data = {x["id"]: dict(duration=x["duration"], refs=x["refs"], participant=x["participant"]) for x in vids(split)}
    label_only = lambda v: 3 * (sc.smooth(lab.luna_change(v, len(lab.emb(ri.B16, v)), "object", "bf"), 3)
                                + 0.5 * sc.smooth(lab.luna_change(v, len(lab.emb(ri.B16, v)), "action", "bf"), 3)) + 1e-3 * sc.zn(sc.cos_change(lab.emb(ri.B16, v), 3))
    res = {}
    for name, fn in (("s1", ri.CONFIGS["base_b16_w1"]), ("s1_luna", lambda v: ri.lfuse(v, ("bf",))), ("luna_only", label_only)):
        s, c = lab.curve({v: fn(v) for v in data}, data, dens=DENS)
        res[name] = dict(summary=s, curve=c); print(name, s, flush=True)
    res["difference_s1_luna_minus_s1"] = round(res["s1_luna"]["summary"]["main"] - res["s1"]["summary"]["main"], 4)
    print("difference", res["difference_s1_luna_minus_s1"])
    (HERE / "runs" / f"score_{split}.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")


def declare(split):
    """선택용에서 고른 굵기로 영상 쌍 차이의 편차를 재고, 확인용 채점 전에 커밋할 선언 파일을 쓴다."""
    import random
    sys.path.insert(0, str(B / "20261102_S15P31E109-375_s1_strength"))
    import lab, run_iter as ri
    from ek_eval import match_boundaries
    lab.WORK = WORK
    lab.LUNA_RUNS["bf"] = [(f"{HERE.name}/runs", (RUN[split],))]
    data = {x["id"]: dict(duration=x["duration"], refs=x["refs"]) for x in vids(split)}
    S = json.loads((HERE / "runs" / f"score_{split}.json").read_text(encoding="utf-8"))
    fns = {"s1": ri.CONFIGS["base_b16_w1"], "s1_luna": lambda v: ri.lfuse(v, ("bf",))}
    C = {}
    for name, fn in fns.items():
        sc_, s = {v: fn(v) for v in data}, S[name]["summary"]
        C[name] = {lv: {v: (len(match_boundaries(p, x["refs"][lv], 2.0)), len(p), len(x["refs"][lv]))
                        for v, x in data.items() for p in [lab.pick(sc_[v], round(s[f"d_{lv}"] * x["duration"] / 60), dur=x["duration"])]} for lv in lab.LEVELS}
    def main_of(n, vs):
        f = lambda lv: 2 * sum(C[n][lv][v][0] for v in vs) / max(1, sum(C[n][lv][v][1] + C[n][lv][v][2] for v in vs))
        return (f("action") + f("object")) / 2
    vs = list(data); rng = random.Random(20261107)
    ds = sorted(main_of("s1_luna", b) - main_of("s1", b) for b in ([rng.choice(vs) for _ in vs] for _ in range(2000)))
    m = sum(ds) / len(ds); sd = (sum((d - m) ** 2 for d in ds) / len(ds)) ** .5
    out = dict(rule="preregistration 확정본: 선택용 20편에서 고른 굵기, 확인용 60편 1회 채점", d_grid=DENS,
               methods={n: {k: S[n]["summary"][k] for k in ("d_action", "d_object", "main")} for n in ("s1", "s1_luna", "luna_only")},
               select_difference=S["difference_s1_luna_minus_s1"], select_ci95=[round(ds[50], 4), round(ds[1949], 4)], select_paired_sd=round(sd, 4),
               mde_confirm60_80pct=round(2.8 * sd * (len(vs) / 60) ** .5, 4),
               random_at_chosen_d={n: {lv: S[n]["curve"][str(S[n]["summary"][f"d_{lv}"])][f"rand_{lv}"] for lv in lab.LEVELS} for n in ("s1", "s1_luna")})
    (HERE / "final_confirm.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=1))


def confirm(_):
    """확인용 60편 1회 채점. 굵기는 final_confirm.json 그대로, 이미 결과가 있으면 다시 채점하지 않는다."""
    import random
    out_p = HERE / "runs" / "locked_confirm.json"
    if out_p.exists():
        raise SystemExit("확인용은 이미 채점했다")
    sys.path.insert(0, str(B / "20261102_S15P31E109-375_s1_strength"))
    import lab, run_iter as ri, scorers as sc
    from ek_eval import match_boundaries
    lab.WORK = WORK
    lab.LUNA_RUNS["bf"] = [(f"{HERE.name}/runs", (RUN["confirm"],))]
    D = json.loads((HERE / "final_confirm.json").read_text(encoding="utf-8"))["methods"]
    data = {x["id"]: dict(duration=x["duration"], refs=x["refs"]) for x in vids("confirm")}
    label_only = lambda v: 3 * (sc.smooth(lab.luna_change(v, len(lab.emb(ri.B16, v)), "object", "bf"), 3)
                                + 0.5 * sc.smooth(lab.luna_change(v, len(lab.emb(ri.B16, v)), "action", "bf"), 3)) + 1e-3 * sc.zn(sc.cos_change(lab.emb(ri.B16, v), 3))
    fns = {"s1": ri.CONFIGS["base_b16_w1"], "s1_luna": lambda v: ri.lfuse(v, ("bf",)), "luna_only": label_only}
    vs = list(data)
    def table(tol):
        C = {}
        for n, fn in fns.items():
            s_ = {v: fn(v) for v in vs}
            C[n] = {lv: {v: (len(match_boundaries(p, data[v]["refs"][lv], tol)), len(p), len(data[v]["refs"][lv]))
                         for v in vs for p in [lab.pick(s_[v], round(D[n][f"d_{lv}"] * data[v]["duration"] / 60), dur=data[v]["duration"])]} for lv in lab.LEVELS}
        return C
    def f(C, n, lv, b):
        return 2 * sum(C[n][lv][v][0] for v in b) / max(1, sum(C[n][lv][v][1] + C[n][lv][v][2] for v in b))
    def main_of(C, n, b):
        return (f(C, n, "action", b) + f(C, n, "object", b)) / 2
    rng = random.Random(20261107)
    boots = [[rng.choice(vs) for _ in vs] for _ in range(2000)]
    res = {}
    for tol in (2.0, 3.0, 5.0):
        C = table(tol)
        ds = sorted(main_of(C, "s1_luna", b) - main_of(C, "s1", b) for b in boots)
        res[f"tol{tol:g}"] = dict(methods={n: dict(F_action=round(f(C, n, "action", vs), 4), F_object=round(f(C, n, "object", vs), 4), main=round(main_of(C, n, vs), 4)) for n in fns},
                                  difference=round(main_of(C, "s1_luna", vs) - main_of(C, "s1", vs), 4), ci95=[round(ds[50], 4), round(ds[1949], 4)])
    d, lo = res["tol2"]["difference"], res["tol2"]["ci95"][0]
    res["verdict"] = "결합 이득 유지" if d >= 0.02 and lo > 0 else ("이 조건에서 이득 없음" if d < 0.01 else "판단 불가")
    res["random_tol2"] = {n: {lv: round(lab.random_f1(data, lv, D[n][f"d_{lv}"]), 4) for lv in lab.LEVELS} for n in ("s1", "s1_luna")}
    out_p.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    {"frames": frames, "emb": emb, "luna": luna, "score": score, "declare": declare, "confirm": confirm}[sys.argv[1]](sys.argv[2])
