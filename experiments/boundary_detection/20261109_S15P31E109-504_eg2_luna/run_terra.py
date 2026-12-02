"""Luna 120장 1초 판독(369 run_luna.py)과 같은 입력·지시문을 gpt-6.1-terra로 읽는다. 모델 이름만 바꾼다.
python run_terra.py --run terra_full --selection <selection_dev.json> --batch 120 --width 448 --prompt prompt_v4f.txt --runs-dir runs
python run_terra.py score   # 개발 23편 채점 → runs/terra_dev.json
python run_terra.py locked  # final_terra.json으로 잠금 35편 1회 → runs/terra_locked.json
"""
import json, pathlib, sys

HERE = pathlib.Path(__file__).resolve().parent
B = HERE.parent
sys.path.insert(0, str(B / "20261101_S15P31E109-369_ek100_luna_seg"))
sys.path.insert(0, str(B / "20261102_S15P31E109-375_s1_strength"))


def score():
    import lab
    import run_iter as ri
    lab.LUNA_RUNS["terra"] = [(f"{HERE.name}/runs", ("terra_full", "terra_st"))]
    data = lab.dataset("dev"); res = {}
    for name, kind in (("ref", "b120f"), ("terra", "terra")):
        s, c = lab.curve({v: ri.lfuse(v, (kind,)) for v in data}, data, with_random=False); res[name] = dict(summary=s, curve=c); print(name, s, flush=True)
    res["gain"] = round(res["terra"]["summary"]["main"] - res["ref"]["summary"]["main"], 4); print("gain", res["gain"])
    (HERE / "runs" / "terra_dev.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")


def locked():
    """개발에서 정한 굵기로 잠금 35편을 1회 채점한다. eval_504와 같은 bootstrap."""
    import lab
    import run_iter as ri
    import random
    from eval_504 import counts, f1
    lab.LUNA_RUNS["terra"] = [(f"{HERE.name}/runs", ("terra_ho", "terra_h2", "terra_tst"))]
    D = json.loads((HERE / "final_terra.json").read_text(encoding="utf-8")); data = lab.dataset("locked"); vs = list(data); C, res = {}, {}
    for name, kind in (("ref", "b120f"), ("terra", "terra")):
        m = D["methods"][name]; s = {v: ri.lfuse(v, (kind,)) for v in vs}
        C[name] = counts(s, data, m["d_action"], "action"), counts(s, data, m["d_object"], "object")
        a, o = f1(C[name][0], vs), f1(C[name][1], vs); res[name] = dict(F_action=round(a, 4), F_object=round(o, 4), main=round((a + o) / 2, 4)); print(name, res[name], flush=True)
    rng = random.Random(20261109); boots = [[rng.choice(vs) for _ in vs] for _ in range(2000)]
    x = sorted(((f1(C["terra"][0], b) + f1(C["terra"][1], b)) - (f1(C["ref"][0], b) + f1(C["ref"][1], b))) / 2 for b in boots)
    res["vs_ref"] = dict(point=round(res["terra"]["main"] - res["ref"]["main"], 4), lo95=round(x[50], 4), hi95=round(x[1949], 4)); print(res["vs_ref"])
    (HERE / "runs" / "terra_locked.json").write_text(json.dumps(dict(videos=len(vs), results=res), ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    if sys.argv[1:] == ["score"]:
        score()
    elif sys.argv[1:] == ["locked"]:
        sys.path.insert(0, str(HERE)); locked()
    else:
        import run_luna
        run_luna.MODEL = "gpt-6.1-terra"
        run_luna.main()
