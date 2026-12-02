"""Assemble report/S1_후보검출_방법별_특성_보고서.md = report/body.md + generated appendices.

Edit report/body.md, then run:  python tools/assemble_report.py
"""
from __future__ import annotations

import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FAM = {"Baseline/control": "기준선", "Pixel motion": "픽셀 움직임", "Colour/texture statistics": "색·질감 통계",
       "CLIP embedding": "CLIP 임베딩", "Gemma embedding": "Gemma 임베딩"}


def main():
    body = (ROOT / "report/body.md").read_text(encoding="utf-8")
    with (ROOT / "report/method_catalog.csv").open(encoding="utf-8-sig", newline="") as f:
        cat = list(csv.DictReader(f))
    names = ["| 보고서 이름 | 결과 파일의 ID | 계열 | 출처 |", "|---|---|---|---|"] + \
            [f"| {r['name']} | `{r['method_id']}` | {FAM[r['features']]} | {r['source']} |" for r in cat]
    hashes = (ROOT / "report/data/code_hashes.md").read_text(encoding="utf-8")
    appendix = ("\n## 부록 A. 방법 이름 대응\n\n" + "\n".join(names) + "\n"
                "\n## 부록 B. 코드·자료 해시\n\nRobotable 폴더는 Git으로 관리되지 않으므로 커밋 대신 파일 해시를 기록한다. "
                "Dataset 기준 커밋은 `935cf2c5f64c3d7c8ec9e1b898def15dd77840eb`이다.\n\n" + hashes)
    out = ROOT / "report" / "S1_후보검출_방법별_특성_보고서.md"
    out.write_text(body.rstrip() + "\n" + appendix, encoding="utf-8")
    print("wrote", out)


if __name__ == "__main__":
    main()
