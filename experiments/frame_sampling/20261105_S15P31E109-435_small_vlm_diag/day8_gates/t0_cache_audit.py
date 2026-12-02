"""T0 캐시 불일치 감사 (S15P31E109-494). 모델 호출 없음.

질문: day5 보고서의 "같은 캐시 재채점 0.388 대 A 0.342"는 무엇이 달라서 생겼나?
1. 채점이 결정적인가: 같은 원자료를 임시 폴더에서 두 번 채점해 커밋된 score.json과 비교한다(원본 폴더는 건드리지 않음).
2. 입력이 같은가: 지시문·참조·표본 파일의 sha256, 출력의 창·시각 구성.
3. 출력이 얼마나 다른가: 프레임마다 (verb, object) 원형이 같은 비율, 창마다 라벨 순서가 완전히 같은 비율.
   - day2 PRO 6000(cache_check) 대 day5 4090 A (다른 기기·다른 시점)
   - day6 A 대 day7 repl48 A (같은 기종 4090·다른 시점, 같은 48구간)

  python day8_gates/t0_cache_audit.py
"""
import hashlib, json, pathlib, shutil, subprocess, sys, tempfile

HERE = pathlib.Path(__file__).resolve().parent
D = HERE.parent
sys.path.insert(0, str(D / "day4_e2e"))
import fine as F  # noqa: E402
PY = sys.executable


def sha(p):
    return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()[:16]


def rescore(script, src_files, names):
    out = []
    for _ in range(2):
        with tempfile.TemporaryDirectory() as t:
            for f, n in zip(src_files, names):
                shutil.copy(f, pathlib.Path(t) / n)
            subprocess.run([PY, str(script), "--runs", t], check=True, capture_output=True)
            out.append(json.loads((pathlib.Path(t) / "score.json").read_text(encoding="utf-8")))
    return out


def frames(path):
    rows = {}
    for line in pathlib.Path(path).read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        for x in r["rows"]:
            rows[(r["win"], int(x["t"]))] = x
    return rows


def agree(p1, p2):
    a, b = frames(p1), frames(p2)
    keys = sorted(set(a) & set(b))
    same = sum(F.key(a[k]) == F.key(b[k]) for k in keys)
    wins = sorted({k[0] for k in keys})
    wsame = sum(all(F.key(a[k]) == F.key(b[k]) for k in keys if k[0] == w) for w in wins)
    failed = sum(a[k].get("visibility") == "failed" or b[k].get("visibility") == "failed" for k in keys)
    return dict(frames=len(keys), frame_key_agree=round(same / len(keys), 4), windows=len(wins),
                window_identical=round(wsame / len(wins), 4), frames_failed_either=failed,
                only_in_first=len(set(a) - set(b)), only_in_second=len(set(b) - set(a)))


def main():
    res = {}
    # 1. 채점 결정성
    d5 = D / "day5_prompt"
    s_pod = rescore(d5 / "score.py", [d5 / "runs/pod/A.jsonl"], ["A.jsonl"])
    s_cc = rescore(d5 / "score.py", [d5 / "runs/cache_check/A.jsonl"], ["A.jsonl"])
    com_pod = json.loads((d5 / "runs/pod/score.json").read_text(encoding="utf-8"))
    com_cc = json.loads((d5 / "runs/cache_check/score.json").read_text(encoding="utf-8"))
    pick = lambda s: {k: s["A"][k] for k in ("precision", "recall", "f1")} if "A" in s else s
    res["rescore"] = dict(
        day5_A=dict(run1=pick(s_pod[0]), run2=pick(s_pod[1]), committed=pick(com_pod),
                    identical=s_pod[0] == s_pod[1] and pick(s_pod[0]) == pick(com_pod)),
        day2_cache_check=dict(run1=pick(s_cc[0]), run2=pick(s_cc[1]), committed=pick(com_cc),
                              identical=s_cc[0] == s_cc[1] and pick(s_cc[0]) == pick(com_cc)))
    # 2. 입력 해시
    res["inputs_sha256_16"] = {
        "prompt_read.txt": sha(D / "prompt_read.txt"),
        "reference_boundaries.json": sha(F.F5 / "runs/ref/reference_boundaries.json"),
        "day5 sample48.json": sha(d5 / "sample48.json"),
        "day6 sample48.json": sha(D / "day6_overlap/sample48.json"),
    }
    # 3. 출력 일치
    res["agreement"] = {
        "day2_PRO6000_vs_day5_4090 (day5 표본)": agree(d5 / "runs/cache_check/A.jsonl", d5 / "runs/pod/A.jsonl"),
        "day6_4090_vs_day7_4090 (day6 표본)": agree(D / "day6_overlap/runs/pod/A.jsonl", D / "day7_overlap_id/runs/pod/repl48_A.jsonl"),
    }
    (HERE / "t0").mkdir(exist_ok=True)
    (HERE / "t0/t0_audit.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    print(json.dumps(res, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
