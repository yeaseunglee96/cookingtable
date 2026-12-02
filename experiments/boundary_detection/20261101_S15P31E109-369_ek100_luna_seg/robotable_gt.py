"""S15P31E109-369: 로보터블 제공 정답 시트(Dataset/Robotable_given_answers, 사람 라벨·작성자 미기록)를 경계로 읽는다. 모델 호출 없음.

경계 = 각 행 시작 시각(첫 행 제외). 2026-10-20 S1 비교와 같은 정의(README "시간 표기"). 1초 안의 시작은 하나로 묶고,
영상 앞뒤 1초 안은 뺀다(EK100 채점과 같음). 시작 표기: `M분S초`, `S초`, `M분 S`, `S`(분 생략) 모두 숫자만 읽는다.
"""
import csv
import pathlib
import re

from ek_eval import clip_edges, dedupe

REPO = pathlib.Path(r"C:/Users/rlead/Desktop/git/robotable_hj_workspace/S15P31E109")
SHEETS = REPO / "Dataset/Robotable_given_answers"


def parse_start(cell: str) -> float | None:
    left = cell.split("~")[0].split("|")[0].strip()
    nums = [int(x) for x in re.findall(r"\d+", left)]
    if not nums:
        return None
    if "분" in left:
        return nums[0] * 60 + (nums[1] if len(nums) > 1 else 0)
    return float(nums[0])


def boundaries(sheet_csv: str, duration: float) -> tuple[list, list]:
    rows = list(csv.reader((SHEETS / sheet_csv).open(encoding="utf-8-sig")))[1:]
    starts, labels = [], []
    for r in rows:
        if not r or not r[0].strip():
            continue
        t = parse_start(r[0])
        if t is not None:
            starts.append(t)
            labels.append(r[1] if len(r) > 1 else "")
    return clip_edges(dedupe(starts[1:]), duration), list(zip(starts, labels))


if __name__ == "__main__":
    import json
    sel = json.loads((pathlib.Path(__file__).parent / "selection_robotable.json").read_text(encoding="utf-8"))
    tot = 0
    for v in sel["videos"]:
        m = sel["meta"][v]
        b, _ = boundaries(m["sheet"], m["duration_s"])
        tot += len(b)
        print(v, len(b), round(len(b) / (m["duration_s"] / 60), 1), "/min")
    print("total", tot)
