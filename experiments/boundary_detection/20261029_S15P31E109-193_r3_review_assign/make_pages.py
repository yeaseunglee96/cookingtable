"""검수자별 페이지(review_<id>.html)를 만든다.

review_data.json 의 50개를 assignment.json 의 범위대로 나눠 template.html 에 넣는다.
페이지마다 자기 10개만 담아, 다른 사람 몫을 실수로 답하지 않게 한다.
실행: python make_pages.py  (이 폴더에서, 추가 패키지 없음)
"""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def main() -> None:
    data = json.loads((HERE / "review_data.json").read_text(encoding="utf-8"))
    plan = json.loads((HERE / "assignment.json").read_text(encoding="utf-8"))
    template = (HERE / "template.html").read_text(encoding="utf-8")
    by_n = {it["n"]: it for it in data["items"]}

    seen: set[int] = set()
    for who in plan["reviewers"]:
        lo, hi = who["items"]
        ns = list(range(lo, hi + 1))
        # 한 경계가 두 사람에게 가거나 빠지면 분배가 틀린 것이므로 페이지를 만들지 않고 멈춘다.
        dup = seen.intersection(ns)
        if dup:
            raise SystemExit(f"중복 배정: {sorted(dup)}")
        missing = [n for n in ns if n not in by_n]
        if missing:
            raise SystemExit(f"없는 번호: {missing}")
        seen.update(ns)

        part = {k: v for k, v in data.items() if k != "items"}
        part["items"] = [by_n[n] for n in ns]
        reviewer = {"id": who["id"], "name": who["name"], "items": [lo, hi]}
        html = (
            template.replace("/*DATA*/null", json.dumps(part, ensure_ascii=False))
            .replace("/*REVIEWER*/null", json.dumps(reviewer, ensure_ascii=False))
            .replace("/*NAME*/", who["name"])
            .replace("/*RANGE*/", f"{lo}~{hi}")
            .replace("/*ID*/", who["id"])
        )
        (HERE / f"review_{who['id']}.html").write_text(html, encoding="utf-8")
        print(f"review_{who['id']}.html  {who['name']}  #{lo}~{hi}")

    if seen != set(by_n):
        raise SystemExit(f"배정되지 않은 번호: {sorted(set(by_n) - seen)}")


if __name__ == "__main__":
    main()
