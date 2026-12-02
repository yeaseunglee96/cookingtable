"""4사이클 준비: EK100 학습 구간을 더 받는다(375 fetch_train.py 그대로 부르고, 기록만 이 폴더 train_more_manifest.jsonl에 남긴다).

python fetch_more.py <새 구간 수> <동시 수>
- 후보 규칙은 375와 같다(주석 덮임 ≥ 0.6, 행위 ≥ 12개/3분, 369·371·잠금 영상 제외, seed 20261102).
- 이미 받은 375 학습 105구간과 이 폴더 기록은 건너뛴다. 받은 클립은 1fps 640px·4fps 프레임만 남기고 바로 지운다.
- 끝에 시험 58편과 원본 영상 겹침을 다시 검사한다.
"""
import json, pathlib, sys
from concurrent.futures import ThreadPoolExecutor

HERE = pathlib.Path(__file__).resolve().parent
S375 = HERE.parent / "20261102_S15P31E109-375_s1_strength"
sys.path.insert(0, str(S375))
import fetch_train as ft  # noqa: E402

MAN = HERE / "train_more_manifest.jsonl"


class _Here:  # extract_and_delete가 lab.HERE / "train_manifest.jsonl"에 쓰는 것을 이 폴더 파일로 돌린다
    def __truediv__(self, name):
        return MAN if name == "train_manifest.jsonl" else S375 / name


def main():
    n_new, par = int(sys.argv[1]), int(sys.argv[2])
    test = {v.split("_s")[0] if "_s" in v else v for v in json.loads((HERE / "pod" / "ek_manifest.json").read_text(encoding="utf-8"))["clips"]}
    done = set()
    for p in (S375 / "train_manifest.jsonl", MAN):
        if p.exists():
            done |= {json.loads(x)["clip_id"] for x in p.read_text(encoding="utf-8").splitlines() if x.strip()}
    wins = [w for w in ft.candidates(n_new + len(done)) if f"{w['video_id']}_s{w['start_s']}" not in done and w["video_id"] not in test][:n_new]
    print("to fetch", len(wins), flush=True)
    ft.lab.HERE = _Here()
    with ThreadPoolExecutor(par) as ex:
        for r in ex.map(ft.job, wins):
            print(json.dumps({k: (r or {}).get(k) for k in ("clip_id", "ok", "fetched_bytes")}), flush=True)
    got = [json.loads(x) for x in MAN.read_text(encoding="utf-8").splitlines() if x.strip()] if MAN.exists() else []
    print("fetched", len(got), "overlap with test", sorted({g["video_id"] for g in got} & test), flush=True)


if __name__ == "__main__":
    main()
