"""등록 D(GPU·호출 없음): 같은 1초 학생(T6 ep1)의 두 판독을 섞는다. 대상은 640px 판독(c1_e1), 행위는 448px 판독(t6ep1_e1).

python mix.py → runs/d1_e1/<영상>/labels.json (58편 전부. 같은 초끼리, 448 행이 없으면 640 행 그대로)
"""
import json, pathlib

HERE = pathlib.Path(__file__).resolve().parent
P499 = HERE.parent / "20261107_ek100_2b_reading"


def load(p):
    return {int(r["t"]): r for r in json.loads(p.read_text(encoding="utf-8"))}


def main():
    n = 0
    for d in sorted((HERE / "runs" / "c1_e1").iterdir()):
        hi, lo = load(d / "labels.json"), load(P499 / "runs" / "t6ep1_e1" / d.name / "labels.json")
        out = []
        for t, r in sorted(hi.items()):
            r = dict(r)
            if t in lo:
                r["verb"] = lo[t]["verb"]
            out.append(r)
        o = HERE / "runs" / "d1_e1" / d.name; o.mkdir(parents=True, exist_ok=True)
        (o / "labels.json").write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8"); n += 1
    print("videos", n)


if __name__ == "__main__":
    main()
