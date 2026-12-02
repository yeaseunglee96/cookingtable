"""R1·R3을 팀이 이미 가진 판독 기록에 적용한다(모델 호출 없음). 앱 판정 코드의 요리 비율·R1·R3만 계산.

python check_existing.py <labels_root> <tag> [every]
  <labels_root>/<clip>/labels.json : [{t, verb, object, desc}] (앱 판독 어휘 38개)
  every: 앱처럼 몇 초마다 한 장을 쓰는지(기본 3). 1초 기록이면 3초마다 골라 앱과 같은 장 수로 맞춘다.
결과: runs/existing_<tag>.json 과 요약 출력.
"""
import json, pathlib, re, sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import rule_r1  # noqa: E402

EAT = re.compile(r"\b(eat|eats|eating|ate|chew|bite|bites|biting|sip|sipping|drink|drinking|slurp|mouth|swallow|tast)", re.I)  # judge_proposed.ts EAT


def main(root, tag, every=3):
    K = rule_r1.kitchen_set(); rows = {}
    for f in sorted(pathlib.Path(root).glob("*/labels.json")):
        lab = [r for r in json.loads(f.read_text(encoding="utf-8")) if isinstance(r, dict) and "t" in r]
        lab = [r for r in lab if int(r["t"]) % every == 0]
        if not lab: continue
        app, r1 = rule_r1.shares(lab, K)
        eat = sum(bool(EAT.search(f"{r.get('desc', '')} {r.get('verb', '')}")) for r in lab) / len(lab)
        rows[f.parent.name] = dict(n=len(lab), app_share=app, r1_share=r1, eat_share=round(eat, 3),
                                   now=("not_cooking" if app < 0.1 else "cooking"),
                                   proposed=("not_cooking_R3" if eat >= 0.2 else "not_cooking_R1" if r1 < 0.1 else "cooking"))
    out = HERE / "runs" / f"existing_{tag}.json"
    vals = list(rows.values())
    summ = dict(clips=len(vals), now_not_cooking=sum(v["now"] == "not_cooking" for v in vals),
                proposed_not_cooking=sum(v["proposed"] != "cooking" for v in vals),
                r3_flagged=[k for k, v in rows.items() if v["proposed"] == "not_cooking_R3"],
                r1_rescued=[k for k, v in rows.items() if v["now"] == "not_cooking" and v["proposed"] == "cooking"],
                still_not_cooking=[k for k, v in rows.items() if v["proposed"] == "not_cooking_R1"],
                eat_share_max=max(v["eat_share"] for v in vals), app_share_median=sorted(v["app_share"] for v in vals)[len(vals) // 2])
    out.write_text(json.dumps(dict(source=str(root), every=every, summary=summ, clips=rows), ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(summ, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 3)
