"""갈래별 대상·행위가 교사(같은 3초 격자 Luna, luna_e3)와 같은 초에 얼마나 일치하나(개발 23편, 정확 문자열). 모델 호출 없음.

python agree.py <갈래...>   # 499 runs/ 또는 이 폴더 runs/에서 찾는다 → runs/agree_dev.json에 덧붙임
"""
import json, pathlib, sys

HERE = pathlib.Path(__file__).resolve().parent
P499 = HERE.parent / "20261107_ek100_2b_reading"
DEV = [d.name for d in (HERE / "runs" / "sw_obj").iterdir()]   # 개발 23편(swap.py가 만든 목록과 같음)


def rows(kind, v):
    for base in (HERE / "runs", P499 / "runs"):
        p = base / kind / v / "labels.json"
        if p.exists():
            return {int(r["t"]): r for r in json.loads(p.read_text(encoding="utf-8"))}
    raise FileNotFoundError(kind)


def n(x):
    return (x or "").strip().lower()


def main():
    out_p = HERE / "runs" / "agree_dev.json"
    out = json.loads(out_p.read_text(encoding="utf-8")) if out_p.exists() else {}
    for k in sys.argv[1:]:
        o = a = tot = ch = 0; objs = set()
        for v in DEV:
            s, t = rows(k, v), rows("luna_e3", v)
            both = [x for x in s if x in t]
            o += sum(n(s[x]["object"]) == n(t[x].get("object")) for x in both)
            a += sum(n(s[x]["verb"]) == n(t[x].get("verb")) for x in both)
            tot += len(both)
            xs = [n(s[x]["object"]) for x in sorted(s)]; ch += sum(p != q for p, q in zip(xs, xs[1:]))
            objs |= set(xs)
        out[k] = dict(obj_agree=round(o / tot, 3), act_agree=round(a / tot, 3), obj_changes=ch, distinct_objects=len(objs), rows=tot)
        print(k, out[k])
    out_p.write_text(json.dumps(out, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
