"""S15P31E109-370: 초 단위 라벨(labels.json)을 공유 헤더(start_s,end_s,label) 구간 CSV로 내보낸다. 모델 호출 없음.
- segments_action.csv: (동사|대상)이 바뀌는 곳마다 구간
- segments_core.csv: S15P31E109-369 core 규칙(손 이동·도구·물·기타는 앞 구간을 이어 받음)으로 묶은 동사 묶음 구간
둘 다 AI 초안(사람 검수 아님)이다. 사람 라벨 파일 이름(labels_<작성자>.csv·labels.csv)을 쓰지 않는다.
실행: python export_segments.py --run ai100_b72w448
"""
import argparse, csv, json, pathlib, sys
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "20261101_S15P31E109-369_ek100_luna_seg"))
from evaluate_runs import keys  # noqa: E402

def segs(k, dur):
    out = []
    for t, key in enumerate(k):
        if out and out[-1][2] == key:
            out[-1][1] = t + 1
        else:
            out.append([t, t + 1, key])
    if out:
        out[-1][1] = round(dur, 3)
    return out

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--run", required=True); a = ap.parse_args()
    sel = json.loads((HERE / "selection_ai100.json").read_text(encoding="utf-8"))
    n = 0
    for v in sel["videos"]:
        d = HERE / "runs" / a.run / v
        if not (d / "labels.json").exists():
            continue
        rows = json.loads((d / "labels.json").read_text(encoding="utf-8"))
        dur = sel["clip_meta"][v]["duration_s"]
        for lv, name in (("action", "segments_action.csv"), ("core", "segments_core.csv")):
            with open(d / name, "w", newline="", encoding="utf-8") as f:
                w = csv.writer(f, lineterminator="\n"); w.writerow(["start_s", "end_s", "label"]); w.writerows(segs(keys(rows, lv), dur))
        n += 1
    print(n, "clips exported")

if __name__ == "__main__":
    main()
