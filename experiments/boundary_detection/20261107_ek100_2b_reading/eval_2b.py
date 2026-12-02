"""EK100 사람 정답으로 판독 라벨(2B·Luna)을 채점한다. 375 채점기(lab·run_iter)를 그대로 부른다. 모델 호출 없음.

python eval_2b.py convert <pod_out_dir>     # 2B jsonl → runs/<갈래>/<영상>/labels.json, Luna 1초 라벨을 3초로 솎은 대조군도 만든다
python eval_2b.py dev                       # 개발 23편: 방법마다 굵기 d 곡선 → runs/dev_curves.json
python eval_2b.py locked <선언.json>        # 잠금 35편: 선언한 d로 한 번 → runs/locked_<선언>.json

방법 이름
- base            : 출발점 S1(CLIP B/16 창 1), 375와 같음
- lfuse:<kind>    : S1 + 라벨 바뀜(대상·행위) + 라벨 문장 의미 거리 = 375 잠금 lfuse_b120f+ltext_obj_vo와 같은 식
- only:<kind>     : 라벨 바뀜만(S1은 동점 깨기 0.001) = 판독 자체의 경계 정보
kind: b120f(375 Luna 120장 1초), luna_e3(같은 Luna를 3초로 솎음), base_e3·lora_e3·base_e1·lora_e1(2B)
"""
import json, pathlib, random, sys

HERE = pathlib.Path(__file__).resolve().parent
L375 = HERE.parent / "20261102_S15P31E109-375_s1_strength"
sys.path.insert(0, str(L375))
import lab  # noqa: E402
import run_iter as ri  # noqa: E402
import scorers as sc  # noqa: E402
from ek_eval import match_boundaries  # noqa: E402

ARMS = ("base_e3", "lora_e3", "base_e1", "lora_e1", "q27_e3", "q27_e3r", "lora_w32", "base_w32", "lora_h8", "base_h8", "sonnet_app", "sonnet_single", "sonnet_single_e1", "luna_r3", "luna_r6", "t1ep1_e3", "t1ep2_e3", "t2ep1_e3", "t2ep2_e3", "t3ep1_e3", "t3ep2_e3", "t3ep3_e3", "t4ep2_e3", "t4ep3_e3", "t4ep4_e3", "q_t3ep2_fp8_e3", "q_t3ep2_bf16_e3", "q_t4ep4_fp8_e3", "q_lora_fp8_e3", "t5ep1_e3", "t5ep2_e3", "t5ep3_e3", "t6ep1_e1", "t6ep1_e3", "t5ep2_e1", "t7ep1_e3")
for k in ARMS + ("luna_e3",):
    lab.LUNA_RUNS[k] = [(f"{HERE.name}/runs", (k,))]
N_BOOT, SEED = 2000, 20261107


def method(name):
    if name == "base":
        return ri.CONFIGS["base_b16_w1"]
    kind_, k = name.split(":")
    if kind_ == "ens":   # 8사이클: 여러 판독을 같은 결합식에 평균으로 넣는다(375 lfuse의 kinds 여럿)
        ks = tuple(k.split("+"))
        return lambda v: ri.lfuse(v, ks)
    if kind_ == "lfuse":
        return lambda v: ri.lfuse(v, (k,))
    if kind_ == "only":
        return lambda v: 3 * (sc.smooth(lab.luna_change(v, len(lab.emb(ri.B16, v)), "object", k), 3)
                              + 0.5 * sc.smooth(lab.luna_change(v, len(lab.emb(ri.B16, v)), "action", k), 3)) + 1e-3 * sc.zn(sc.cos_change(lab.emb(ri.B16, v), 3))
    raise ValueError(name)


METHODS = ["base"] + [f"{m}:{k}" for k in ("b120f", "luna_e3") + ARMS for m in ("lfuse", "only")]


def recover_id_is_second(r):
    """사후 복구(참고용, q27_e3r): 사진 번호 자리에 초를 적은 답. id 집합이 그 창의 초와 정확히 같고 행 수가 같을 때만 받는다."""
    import re
    for txt in (r.get("retry_text"), r.get("text")):
        if not txt:
            continue
        m = re.search(r"\{\s*\"frames\"\s*:\s*\[.*\]\s*\}", txt, re.S)
        if not m:
            continue
        try:
            fr = json.loads(m.group(0))["frames"]
        except Exception:
            continue
        if len(fr) == len(r["ts"]) and sorted(x.get("id") for x in fr) == sorted(r["ts"]):
            return [dict(x, t=x["id"]) for x in fr]
    return None


def convert(pod_out, recover=False):
    pod_out = pathlib.Path(pod_out)
    stats = {}
    for arm in ARMS:
        src = arm[:-1] if (recover and arm.endswith("r")) else arm
        if recover != arm.endswith("r"):
            continue
        p = pod_out / f"{src}.jsonl"
        if not p.exists():
            continue
        by, fail, rec = {}, 0, 0
        for line in p.read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            if not r["ok"]:
                fixed = recover_id_is_second(r) if recover else None
                if fixed is None:
                    fail += 1
                    continue
                r = dict(r, rows=fixed); rec += 1
            for row in r["rows"]:
                verb = (row.get("verb") or "").strip().lower() or "none"
                by.setdefault(r["clip"], []).append(dict(t=int(row["t"]), verb=verb, object=(row.get("object") or "").strip().lower(),
                                                         desc=row.get("state") or "", visibility=row.get("visibility")))
        for v, rows in by.items():
            d = HERE / "runs" / arm / v; d.mkdir(parents=True, exist_ok=True)
            (d / "labels.json").write_text(json.dumps(sorted(rows, key=lambda x: x["t"]), ensure_ascii=False), encoding="utf-8")
        stats[arm] = dict(videos=len(by), failed_windows=fail, recovered_windows=rec)
    if recover:
        print(json.dumps(stats, indent=1)); return
    # 대조군: 같은 Luna 1초 라벨을 3초 간격으로 솎는다(모델은 같고 간격만 2B 앱 설정과 같게)
    n = 0
    for split in ("dev", "locked"):
        for v in lab.dataset(split):
            rows = [r for r in lab.luna_rows(v, "b120f") if int(r["t"]) % 3 == 0]
            d = HERE / "runs" / "luna_e3" / v; d.mkdir(parents=True, exist_ok=True)
            (d / "labels.json").write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8"); n += 1
    stats["luna_e3"] = dict(videos=n)
    print(json.dumps(stats, indent=1))
    (HERE / "runs" / "convert_stats.json").write_text(json.dumps(stats, indent=1), encoding="utf-8")


def available(name):
    if name == "base":
        return True
    if name.startswith("ens:"):
        return all(available("lfuse:" + x) for x in name.split(":")[1].split("+"))
    k = name.split(":")[1]
    return k == "b120f" or ((HERE / "runs" / k).exists() and all((HERE / "runs" / k / v / "labels.json").exists() for v in lab.dataset("dev")))


ENS = ["ens:t5ep2_e3+t6ep1_e1", "ens:t3ep2_e3+t4ep4_e3+t5ep2_e3", "ens:t6ep1_e1+t6ep1_e3", "ens:t3ep2_e3+t4ep4_e3+t5ep2_e3+t6ep1_e1",
       "ens:t4ep4_e3+t6ep1_e1"]


def dev(only=None):
    data = lab.dataset("dev")
    out = {}
    for name in (only or METHODS):
        if not available(name):
            continue
        fn = method(name)
        summary, curve = lab.curve({v: fn(v) for v in data}, data)
        out[name] = dict(summary=summary, curve=curve)
        print(name, summary, flush=True)
    (HERE / "runs" / ("dev_curves.json" if not only else "dev_curves_ens.json")).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")


def counts(scores, data, d, lv):
    out = {}
    for v, x in data.items():
        p = lab.pick(scores[v], round(d * x["duration"] / 60), dur=x["duration"])
        out[v] = (len(match_boundaries(p, x["refs"][lv], 2.0)), len(p), len(x["refs"][lv]))
    return out


def f1(c, vids):
    tp = sum(c[v][0] for v in vids); k = sum(c[v][1] for v in vids); n = sum(c[v][2] for v in vids)
    return 2 * tp / (k + n) if k + n else 0.0


def locked(decl_name):
    decl = json.loads((HERE / decl_name).read_text(encoding="utf-8"))
    data = lab.dataset("locked"); vids = list(data)
    res, C = {}, {}
    for name, m in decl["methods"].items():
        fn = method(name)
        sc_ = {v: fn(v) for v in vids}
        ca, co = counts(sc_, data, m["d_action"], "action"), counts(sc_, data, m["d_object"], "object")
        C[name] = (ca, co)
        res[name] = dict(role=m.get("role", ""), F_action=round(f1(ca, vids), 4), F_object=round(f1(co, vids), 4))
        res[name]["main"] = round((res[name]["F_action"] + res[name]["F_object"]) / 2, 4)
        print(name, res[name], flush=True)
    rng = random.Random(SEED)
    boots = [[rng.choice(vids) for _ in vids] for _ in range(N_BOOT)]
    for name in res:
        res[name]["diff"] = {}
        for ref in decl["compare_to"]:
            if ref == name or ref not in C:
                continue
            d = sorted(((f1(C[name][0], s) + f1(C[name][1], s)) - (f1(C[ref][0], s) + f1(C[ref][1], s))) / 2 for s in boots)
            res[name]["diff"][ref] = dict(point=round(res[name]["main"] - res[ref]["main"], 4), lo95=round(d[int(.025 * N_BOOT)], 4),
                                          hi95=round(d[int(.975 * N_BOOT) - 1], 4))
    out = dict(declaration=decl_name, videos=len(vids), minutes=round(sum(x["duration"] for x in data.values()) / 60, 1), results=res)
    (HERE / "runs" / f"locked_{decl_name.replace('.json', '')}.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    {"convert": lambda: convert(sys.argv[2], len(sys.argv) > 3 and sys.argv[3] == "--recover"), "dev": dev, "dev_ens": lambda: dev(ENS), "locked": lambda: locked(sys.argv[2])}[sys.argv[1]]()
