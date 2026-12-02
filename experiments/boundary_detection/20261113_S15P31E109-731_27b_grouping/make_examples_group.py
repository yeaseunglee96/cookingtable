"""1단계 학습 자료: 마디 4-15의 판독 예제(train_data.tar의 examples.json, 422개) 그대로 + 클립마다 단계 묶기 예제 1개·한국어 예제 1개(글만).

묶기 예제: 지시문 = 앱이 27B에 보내는 묶기 지시문과 같은 글(app_flow: LEAN + prompt_recipe({LOG}=logText(Sonnet 판독 줄), {N}=클립 초)),
           목표 = Sonnet 묶기 답의 마지막 JSON 객체를 빈칸 없이 다시 쓴 것.
한국어 예제: 지시문 = LEAN + prompt_ko({DISH}="unknown", {LINES}=Sonnet 단계 글 번호 목록), 목표 = Sonnet 한국어 답의 마지막 JSON 객체.
Sonnet 답이 앱 형식으로 끝나지 않은 클립(묶기 실패, 한국어 수 ≠ 단계 수)은 그 예제를 뺀다. 바퀴 수는 4-15 examples.json의 값 그대로.
python make_examples_group.py <4-15 학습 자료를 푼 폴더> <출력 폴더>
"""
import hashlib, json, pathlib, shutil, sys

ME = pathlib.Path(__file__).resolve().parent
P701 = ME.parent / "20261112_S15P31E109-701_apifree_pipeline"
P716 = ME.parent / "20261112_S15P31E109-716_27b_sonnet_distill" / "runs/20261112_run1"
sys.path.insert(0, str(P701 / "pod"))
import app_flow as A  # noqa: E402

TG = ME / "runs/20261113_run1/teacher_group"
dump = lambda o: json.dumps(o, ensure_ascii=False, separators=(",", ":"))


def main():
    src, dst = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
    E = json.loads((src / "examples.json").read_text(encoding="utf-8"))
    add, dropped = [], []
    for f in sorted(TG.glob("*.json")):
        r = json.loads(f.read_text(encoding="utf-8"))
        cid = r["clip"]
        t = json.loads((P716 / "teacher" / f"{cid}_o0.json").read_text(encoding="utf-8"))
        calls = r["tries"][-1]["calls"] if r["tries"] else []
        rc = next((c for c in calls if c["stage"] == "recipe" and c.get("ok")), None)
        kc = next((c for c in calls if c["stage"] == "ko" and c.get("ok")), None)
        if r["state"] != "ok" or not rc:
            dropped.append(dict(clip=cid, why="recipe_failed", state=r["state"])); continue
        rprompt = A.LEAN + "\n\n" + A.RECIPE.replace("{LOG}", A.log_text(t["rows"], r["seconds"], r["every"])).replace("{N}", str(r["seconds"]))
        add.append(dict(id=f"{cid}_recipe", clip=cid, kind="recipe", sheets=[], prompt=rprompt, target=dump(A.last_json(rc["text"])), n_rows=0))
        if not r["complete"] or not kc:
            dropped.append(dict(clip=cid, why="ko_failed_or_count_mismatch")); continue
        lines = "\n".join(f"{i + 1}. {(x.get('step') if isinstance(x, dict) else '') or ''}" for i, x in enumerate(r["recipe"])).strip()
        kprompt = A.LEAN + "\n\n" + A.KO.replace("{DISH}", "unknown").replace("{LINES}", lines)
        add.append(dict(id=f"{cid}_ko", clip=cid, kind="ko", sheets=[], prompt=kprompt, target=dump(A.last_json(kc["text"])), n_rows=0))
    if dst.resolve() != src.resolve():
        shutil.copytree(src / "sheets", dst / "sheets", dirs_exist_ok=True)
    body = dict(E, examples=E["examples"] + add, n_examples=len(E["examples"]) + len(add), read_examples=len(E["examples"]),
                recipe_examples=sum(1 for x in add if x["kind"] == "recipe"), ko_examples=sum(1 for x in add if x["kind"] == "ko"), group_dropped=dropped)
    s = json.dumps(body, ensure_ascii=False, indent=1)
    (dst / "examples.json").write_text(s, encoding="utf-8")
    print("read", len(E["examples"]), "recipe", body["recipe_examples"], "ko", body["ko_examples"], "dropped", len(dropped), "epochs", E["epochs"],
          "sha256", hashlib.sha256(s.encode()).hexdigest()[:16])


if __name__ == "__main__":
    main()
