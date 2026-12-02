"""마디 4-20 학습 자료 만들기(PC). 정의는 PREREG.md 1·3절.

1) 4-15 학습 자료(train_data.tar: sheets/, teacher/, manifest.json)에서 720p 이상인 AI300 46클립의 선생 답·묶음 사진만 이 작업 폴더로 복사한다.
2) 겹침 대조: 학습 클립(새 142 + AI300 46)의 클립·원본 SHA 앞 12자리와 YouTube ID를 채점 23편·Dataset 16편·잠근 59클립의 식별값과 대조 → overlap_check.json.
   1개라도 있으면 멈춘다.
3) 4-15 make_examples.py를 그대로 불러 examples.json(전부)을 만든다(작업 폴더의 teacher/*.json 전부를 읽음).
   세 어긋남이 다 끝나지 않은 새 클립이 있으면(한도로 멈춘 경우) 그 클립의 선생 답은 teacher_partial/로 옮겨 빼고 적는다.
4) 절반: 묶음마다 클립 SHA-256 순 짝수 번째 → examples_half.json(같은 꼴, 예제만 거른 것).
python make_train727.py <WORK> <train_data_716.tar> <video_count.json> <locked WORK>
"""
import hashlib, json, pathlib, shutil, subprocess, sys, tarfile

ME = pathlib.Path(__file__).resolve().parent
P716 = ME.parent / "20261112_S15P31E109-716_27b_sonnet_distill"


def main():
    work, tar716, cntp, lockw = (pathlib.Path(x) for x in sys.argv[1:5])
    cnt = json.loads(cntp.read_text(encoding="utf-8"))
    use = [c for c in cnt["clips"] if c["use"]]
    old = {c["clip"][:16] for c in use if c["bundle"] == "AI300"}
    new = {c["clip"][:16] for c in use if c["bundle"] != "AI300"}
    # 1) 4-15 자료에서 46클립만
    with tarfile.open(tar716) as tf:
        mem = [m for m in tf.getmembers() if (m.name.startswith("sheets/") or m.name.startswith("teacher/")) and m.isfile()
               and m.name.split("/")[1][:16] in old]
        tf.extractall(work, members=mem)
    t_old = sorted(p.name for p in (work / "teacher").glob("*.json") if p.name[:16] in old)
    # 3절: 세 어긋남이 다 끝난 새 클립만
    partial = []
    for cid in sorted(new):
        fs = [work / "teacher" / f"{cid}_o{o}.json" for o in (0, 1, 2)]
        if not all(f.exists() for f in fs):
            partial.append(cid)
            for f in fs:
                if f.exists():
                    (work / "teacher_partial").mkdir(exist_ok=True); shutil.move(str(f), work / "teacher_partial" / f.name)
    # 2) 겹침 대조
    lockm = json.loads((lockw / "manifest.json").read_text(encoding="utf-8"))["clips"]
    lock12 = {v["clip_sha256"][:12] for v in lockm.values()} | {(v.get("original_sha256") or "")[:12] for v in lockm.values()} - {""}
    lock_groups = {v.get("source_group") for v in lockm.values()}
    ban12 = set(cnt["banned_sha12"]); ban_yt = set(cnt["banned_youtube"])
    trained = [c for c in use if c["clip"][:16] in (old | new) and c["clip"][:16] not in partial]
    ov = [c["clip"] for c in trained if c["clip"][:12] in ban12 | lock12 or (c.get("original") or "")[:12] in ban12 | lock12
          or (c.get("youtube") in ban_yt) or c["group"] in lock_groups]
    oc = dict(train_clips=len(trained), eval_and_dataset_sha12=len(ban12), eval_youtube=len(ban_yt), locked_clips=len(lockm),
              locked_groups=sorted(g for g in lock_groups if g), overlap=ov, old_teacher_files=len(t_old), partial_new_clips=partial)
    (work / "overlap_check.json").write_text(json.dumps(oc, ensure_ascii=False, indent=1), encoding="utf-8")
    assert not ov, ov
    # 3) 예제(4-15 make_examples.py 그대로)
    subprocess.run([sys.executable, "-X", "utf8", str(P716 / "make_examples.py"), str(work)], check=True)
    E = json.loads((work / "examples.json").read_text(encoding="utf-8"))
    # 4) 절반
    half = set()
    for b in ("AI100", "AI200", "AI300", "company"):
        ids = sorted(c["clip"] for c in trained if c["bundle"] == b)
        half |= {x[:16] for x in ids[0::2]}
    H = dict(E); H["examples"] = [e for e in E["examples"] if e["clip"] in half]
    H["n_examples"] = len(H["examples"]); H["n_teacher_rows"] = sum(e["n_rows"] for e in H["examples"]); H["n_clips"] = len({e["clip"] for e in H["examples"]})
    H["half_rule"] = "묶음마다 클립 SHA-256 순 짝수 번째(0,2,4,...)"; H["half_clips"] = sorted(half)
    s = json.dumps(H, ensure_ascii=False, indent=1); (work / "examples_half.json").write_text(s, encoding="utf-8")
    by = {}
    bundle_of = {c["clip"][:16]: c["bundle"] for c in trained}
    for name, X in (("full", E), ("half", H)):
        for e in X["examples"]:
            k = (name, bundle_of[e["clip"]]); by.setdefault(k, set()).add(e["clip"])
        print(name, "예제", len(X["examples"]), "클립", len({e["clip"] for e in X["examples"]}), "바퀴", X["epochs"])
    summ = dict(full=dict(examples=E["n_examples"], clips=E["n_clips"], rows=E["n_teacher_rows"], dropped=len(E["dropped"])),
                half=dict(examples=H["n_examples"], clips=H["n_clips"], rows=H["n_teacher_rows"]),
                clips_by_bundle={f"{k[0]}:{k[1]}": len(v) for k, v in sorted(by.items())}, partial_new_clips=partial,
                sha256=dict(full=hashlib.sha256((work / "examples.json").read_bytes()).hexdigest(), half=hashlib.sha256(s.encode()).hexdigest()))
    (work / "train_summary.json").write_text(json.dumps(summ, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(summ, ensure_ascii=False))


if __name__ == "__main__":
    main()
