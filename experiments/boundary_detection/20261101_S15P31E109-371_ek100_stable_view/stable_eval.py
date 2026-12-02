"""S15P31E109-371: 3분 클립(시선 고정 구간) 실행을 EK100 사람 주석으로 채점한다. 모델 호출 없음.

채점 규칙은 S15P31E109-369 `evaluate_runs.py`·`ek_eval.py`와 같다(수준·후처리·매칭·무작위 기준선).
다른 점은 정답뿐이다: 원본 영상 주석 중 시작이 [start_s, start_s+dur_s)인 행위만 골라 start_s를 빼서 클립 시각으로 옮긴다.
창 시작 전에 시작해 창 안으로 이어지는 행위는 경계를 만들지 않는다(클립 0초 근처 1초는 원래 세지 않음).
실행: python stable_eval.py --selection selection_stable_dev.json --runs st_b18w640 ...
"""
import argparse
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "20261101_S15P31E109-369_ek100_luna_seg"))
import evaluate_runs as ev  # noqa: E402
from ek_eval import annotations, gt_boundaries  # noqa: E402

ev.HERE = HERE  # 실행 폴더를 이 폴더의 runs/로 바꾼다


def clip_refs(clips: dict):
    ann = annotations(sorted({c["video_id"] for c in clips.values()}))
    info, refs = {}, {}
    for cid, c in clips.items():
        s0, d = c["start_s"], c["dur_s"]
        acts = [{**a, "start": a["start"] - s0, "stop": a["stop"] - s0} for a in ann[c["video_id"]] if s0 <= a["start"] < s0 + d]
        info[cid] = {"duration": float(d)}
        refs[cid] = gt_boundaries(acts, float(d))
    return info, refs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--selection", required=True)
    ap.add_argument("--runs", nargs="+", required=True)
    ap.add_argument("--out")
    a = ap.parse_args()
    sel = json.loads((HERE / a.selection).read_text(encoding="utf-8"))
    info, refs = clip_refs(sel["clips"])
    videos = sel["videos"]
    results = [ev.evaluate_run(r, videos, info, refs, ev.MIN_S) for r in a.runs]
    name = a.out or f"eval_{pathlib.Path(a.selection).stem}_{'_'.join(a.runs)}"[:120]
    (HERE / "runs").mkdir(exist_ok=True)
    (HERE / "runs" / f"{name}.json").write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
    print(ev.table(results))


if __name__ == "__main__":
    main()
