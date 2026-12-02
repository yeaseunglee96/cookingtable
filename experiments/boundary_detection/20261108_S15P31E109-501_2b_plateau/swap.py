"""사전 점검 0번(GPU·모델 호출 없음, 개발 23편만): 학생과 교사의 차이가 대상 이름에서 오나, 행위에서 오나.

python swap.py
- 학생 = 499 4사이클 T4 ep4(3초, 잠금 0.601), 교사 = 같은 3초 격자의 Luna 1초 라벨(luna_e3).
- sw_obj: 학생 행위 + 교사 대상 / sw_act: 교사 행위 + 학생 대상. 같은 초끼리만 바꾼다(교사 행이 없으면 학생 그대로).
- 바꿔 끼운 갈래를 499의 lfuse 결합식·개발 곡선으로 채점하고, 대상이 몇 번 바뀌는지(변화율)도 센다.
- 잠금 35편은 쓰지 않는다(진단이지 갈래가 아님).
"""
import json, pathlib, sys

HERE = pathlib.Path(__file__).resolve().parent
P499 = HERE.parent / "20261107_ek100_2b_reading"
sys.path.insert(0, str(P499))
import eval_2b as E  # noqa: E402
lab = E.lab

STU, TEA = "t4ep4_e3", "luna_e3"


def rows(kind, v):
    return {int(r["t"]): r for r in json.loads((P499 / "runs" / kind / v / "labels.json").read_text(encoding="utf-8"))}


def changes(rs, key):
    xs = [rs[t].get(key, "") for t in sorted(rs)]
    return sum(a != b for a, b in zip(xs, xs[1:])) / max(1, len(xs) - 1)


def main():
    data = lab.dataset("dev")
    stats = {k: [] for k in ("stu_obj", "tea_obj", "stu_act", "tea_act", "obj_agree", "act_agree")}
    for arm in ("sw_obj", "sw_act"):
        for v in data:
            s, t = rows(STU, v), rows(TEA, v)
            out = []
            for ts, r in sorted(s.items()):
                r = dict(r)
                if ts in t:
                    if arm == "sw_obj":
                        r["object"] = (t[ts].get("object") or "").strip().lower()
                    else:
                        r["verb"] = (t[ts].get("verb") or "").strip().lower() or "none"
                out.append(r)
            d = HERE / "runs" / arm / v; d.mkdir(parents=True, exist_ok=True)
            (d / "labels.json").write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
            if arm == "sw_obj":
                both = [k for k in s if k in t]
                stats["stu_obj"].append(changes(s, "object")); stats["tea_obj"].append(changes(t, "object"))
                stats["stu_act"].append(changes(s, "verb")); stats["tea_act"].append(changes(t, "verb"))
                stats["obj_agree"].append(sum(s[k]["object"] == (t[k].get("object") or "").strip().lower() for k in both) / max(1, len(both)))
                stats["act_agree"].append(sum(s[k]["verb"] == (t[k].get("verb") or "").strip().lower() for k in both) / max(1, len(both)))
        lab.LUNA_RUNS[arm] = [(f"{HERE.name}/runs", (arm,))]
    res = {}
    for name in (f"lfuse:{STU}", f"lfuse:{TEA}", "lfuse:sw_obj", "lfuse:sw_act"):
        summary, _ = lab.curve({v: E.method(name)(v) for v in data}, data)
        res[name] = summary
        print(name, summary, flush=True)
    res["rates_mean"] = {k: round(sum(x) / len(x), 3) for k, x in stats.items()}
    print(res["rates_mean"])
    (HERE / "runs" / "swap_dev.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
