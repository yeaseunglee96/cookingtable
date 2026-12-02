"""4-15 학습 자료와 1인칭 클립을 한 WORK로 합친다(모델 호출 없음).

전제: <WORK>에 4-15 볼륨 train_data.tar를 풀어 두었고(sheets/, teacher/ 195개, manifest.json → manifest_716.json, examples.json → examples_716.json),
prep_fp.py가 manifest_fp.json과 1인칭 sheets/를 만들었다.
python merge_work.py <WORK> check   → manifest.json(3인칭 65 + 1인칭 N), 3인칭 선생 답은 4-15 것 그대로(teach.py는 1인칭만 부른다)
python merge_work.py <WORK> verify  → make_examples.py가 다시 만든 3인칭 예제가 4-15 examples.json과 같은지(id·목표·지시문) 확인
"""
import json, pathlib, sys

work, mode = pathlib.Path(sys.argv[1]), sys.argv[2]
if mode == "check":
    m716 = json.loads((work / "manifest_716.json").read_text(encoding="utf-8"))
    mfp = json.loads((work / "manifest_fp.json").read_text(encoding="utf-8"))
    assert not set(m716["clips"]) & set(mfp["clips"])
    m = dict(m716); m["clips"] = dict(m716["clips"]); m["clips"].update(mfp["clips"])
    m["first_person"] = {k: v for k, v in mfp.items() if k != "clips"}
    (work / "manifest.json").write_text(json.dumps(m, ensure_ascii=False, indent=1), encoding="utf-8")
    t716 = sorted(p.stem for p in (work / "teacher").glob("*.json"))
    print("clips", len(m["clips"]), "third", len(m716["clips"]), "fp", len(mfp["clips"]), "teacher_files_from_716", len(t716))
else:
    old = {e["id"]: e for e in json.loads((work / "examples_716.json").read_text(encoding="utf-8"))["examples"]}
    new = json.loads((work / "examples.json").read_text(encoding="utf-8"))
    nn = {e["id"]: e for e in new["examples"] if not e["clip"].startswith("ek_")}
    same = set(old) == set(nn) and all(old[k]["target"] == nn[k]["target"] and old[k]["prompt"] == nn[k]["prompt"] and old[k]["sheets"] == nn[k]["sheets"] for k in old)
    fp = [e for e in new["examples"] if e["clip"].startswith("ek_")]
    print(json.dumps(dict(third_person_examples_same_as_716=same, third=len(nn), old=len(old), fp_examples=len(fp),
                          fp_rows=sum(e["n_rows"] for e in fp), total=new["n_examples"], epochs=new["epochs"], dropped=len(new["dropped"]))))
