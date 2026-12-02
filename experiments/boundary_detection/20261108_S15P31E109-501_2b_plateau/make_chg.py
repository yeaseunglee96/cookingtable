"""등록 E: 바뀜 표시 학습 창 만들기(모델 호출 없음). 조사 2차 문서 8절 설계.

python make_chg.py → pod/train_chg.json(이웃 장면 바뀜만), pod/train_chgmid.json(장면 사이 1초 라벨의 짧은 바뀜도 포함)
- 원본 창: pod/train_std.json(499 make_train_ek.py와 같은 826창, 목표 = Luna 1초 라벨의 그 초 행).
- 행마다 "new_object"·"new_action"을 verb 앞에 넣는다(먼저 직전 장면과 비교하게).
  new_object[i] = 대상(소문자·공백 정리)이 직전 장면과 다름, new_action[i] = (행위, 대상)이 직전 장면과 다름. 첫 장면은 false.
  chgmid: 직전 장면 초와 이 장면 초 사이(양 끝 제외)의 Luna 1초 라벨에 다른 대상/행위가 하나라도 있으면 true.
- 보류 행(hold)은 그대로 둔다(손실에서 빠짐). 직전 장면이 보류여도 Luna 원 라벨로 비교한다.
"""
import json, pathlib, re

HERE = pathlib.Path(__file__).resolve().parent
LUNA = HERE.parent / "20261107_ek100_2b_reading" / "runs" / "luna_train_b120"


def n(x):
    return re.sub(r"\s+", " ", str(x or "").strip().lower())


def key(r):
    if r is None:
        return None
    v = n(r.get("verb"))
    return ("none", "") if v == "none" else (v, n(r.get("object")))


def main():
    W = json.loads((HERE / "pod" / "train_std.json").read_text(encoding="utf-8"))["windows"]
    cache, stats = {}, {}
    for mode in ("chg", "chgmid"):
        out, tot, t_obj, t_act = [], 0, 0, 0
        for w in W:
            if w["clip"] not in cache:
                p = LUNA / w["clip"] / "labels.json"
                cache[w["clip"]] = {int(r["t"]): r for r in json.loads(p.read_text(encoding="utf-8"))} if p.exists() else {}
            lab = cache[w["clip"]]
            tgt = []
            for i, (t, r) in enumerate(zip(w["ts"], w["target"])):
                no = na = False
                if i > 0:
                    a, b = key(lab.get(w["ts"][i - 1])), key(lab.get(t))
                    if a is not None and b is not None:
                        no, na = a[1] != b[1], a != b
                    if mode == "chgmid" and b is not None:
                        mids = [key(lab.get(s)) for s in range(w["ts"][i - 1] + 1, t)]
                        no = no or any(m is not None and m[1] != b[1] for m in mids)
                        na = na or any(m is not None and m != b for m in mids)
                row = {"id": r["id"], "new_object": no, "new_action": na}
                row.update({k: v for k, v in r.items() if k != "id"})
                tgt.append(row)
                tot += 1; t_obj += no; t_act += na
            out.append(dict(w, target=tgt, kind="chg"))
        (HERE / "pod" / f"train_{mode}.json").write_text(json.dumps(dict(windows=out), ensure_ascii=False), encoding="utf-8")
        stats[mode] = dict(rows=tot, new_object_rate=round(t_obj / tot, 3), new_action_rate=round(t_act / tot, 3))
    (HERE / "runs" / "chg_stats.json").write_text(json.dumps(stats, indent=1), encoding="utf-8")
    print(stats)


if __name__ == "__main__":
    main()
