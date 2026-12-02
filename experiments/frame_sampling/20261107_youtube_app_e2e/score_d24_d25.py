"""D24 창 원문 일치율과 D25 2B 요리 관문 채점(모델 호출 없음). python score_d24_d25.py <pod_out9/out> → runs/d25_gate_2b.json, runs/d24_fp8_agree.json"""
import json, pathlib, sys

HERE = pathlib.Path(__file__).resolve().parent
OUT = pathlib.Path(sys.argv[1])
exp = json.loads((HERE / "runs" / "gate_expected.json").read_text(encoding="utf-8"))
res = {}
for arm in ("base", "lora"):
    rows = {r["id"]: r for r in (json.loads(l) for l in (OUT / "gate" / f"gate_{arm}.jsonl").read_text(encoding="utf-8").splitlines() if l.strip())}
    core = {k: v for k, v in exp.items() if v["group"] in ("youtube", "company", "synthetic")}
    extra = {k: v for k, v in exp.items() if v["group"] in ("ek100", "breakfast")}
    correct = sum(rows[k]["kind"] == v["expected"] for k, v in core.items())
    cook = [k for k, v in core.items() if v["expected"] == "cooking" and rows[k]["kind"] != "cooking"]
    extra_rej = [k for k in extra if rows[k]["kind"] != "cooking"]
    eat = [k for k, v in core.items() if v["expected"] == "eating"]; syn = [k for k, v in core.items() if v["expected"] == "other"]
    eat_ok, syn_ok = sum(rows[k]["kind"] == "eating" for k in eat), sum(rows[k]["kind"] == "other" for k in syn)
    passed = correct >= 33 and not cook and len(cook) + len(extra_rej) <= 2 and eat_ok >= 7 and syn_ok == 3
    res[arm] = dict(core_correct=f"{correct}/{len(core)}", cooking_rejected_core=cook, cooking_rejected_extra=len(extra_rej), extra_n=len(extra), extra_examples=extra_rej[:10],
                    eating=f"{eat_ok}/{len(eat)}", synthetic=f"{syn_ok}/{len(syn)}", unparsed=sum(r["kind"] is None for r in rows.values()), passed=passed,
                    wrong_core=[(k, v["expected"], rows[k]["kind"]) for k, v in core.items() if rows[k]["kind"] != v["expected"]])
    print(arm, json.dumps(res[arm], ensure_ascii=False))
(HERE / "runs" / "d25_gate_2b.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
a = {(r["clip"], r["offset"]): r for r in (json.loads(l) for l in (OUT / "lorabf16_orig.jsonl").read_text(encoding="utf-8").splitlines() if l.strip())}
b = {(r["clip"], r["offset"]): r for r in (json.loads(l) for l in (OUT / "lorafp8_orig.jsonl").read_text(encoding="utf-8").splitlines() if l.strip())}
keys = a.keys() & b.keys()
same = sum(a[k]["text"] == b[k]["text"] for k in keys)
okf = sum(bool(b[k].get("ok")) for k in keys)
rep = dict(windows=len(keys), identical_text=same, identical_rate=round(same / max(1, len(keys)), 3), fp8_ok=okf, bf16_ok=sum(bool(a[k].get("ok")) for k in keys))
print(rep)
(HERE / "runs" / "d24_fp8_agree.json").write_text(json.dumps(rep, indent=1), encoding="utf-8")
