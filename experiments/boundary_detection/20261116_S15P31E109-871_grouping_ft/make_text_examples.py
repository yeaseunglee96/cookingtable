"""871 학습 자료 중 글만 있는 예제(구간 묶기·한국어 이름)를 만든다. 모델 호출 없음.

정답 출처: 마디 4-22(S15P31E109-731)에서 Sonnet 5.5가 만든 묶기·한국어 답(teacher_group/, 65클립).
지시문: 앱과 같은 글(4-7 app_flow: LEAN + prompt_recipe({LOG}=Sonnet 판독 줄 logText, {N}=클립 초), LEAN + prompt_ko).
731 make_examples_group.py의 묶기·한국어 부분을 그대로 옮겼다(판독 예제 422개는 넣지 않는다. 판독 복습 예제는 Pod에서 793 학습 자료에서 고른다).
평가 23편과 겹치지 않는지 다시 확인한다(716 train_manifest의 overlap_check와 별개로 클립 id·영상 id를 직접 대조).
python make_text_examples.py <출력 json>
"""
import hashlib, json, pathlib, sys

ME = pathlib.Path(__file__).resolve().parent
BD = ME.parent
P701 = BD / "20261112_S15P31E109-701_apifree_pipeline"
P716 = BD / "20261112_S15P31E109-716_27b_sonnet_distill" / "runs/20261112_run1"
TG = BD / "20261113_S15P31E109-731_27b_grouping" / "runs/20261113_run1/teacher_group"
sys.path.insert(0, str(P701 / "pod"))
import app_flow as A  # noqa: E402

dump = lambda o: json.dumps(o, ensure_ascii=False, separators=(",", ":"))


def main():
    labels = json.loads((P701 / "from_697/labels.json").read_text(encoding="utf-8"))["videos"]
    man = json.loads((P716 / "train_manifest.json").read_text(encoding="utf-8"))
    eval_ids = set(labels)
    eval_sha12 = {v.split("-", 1)[1] for v in labels if v.startswith("sha256-")}
    add, dropped, clips = [], [], []
    for f in sorted(TG.glob("*.json")):
        r = json.loads(f.read_text(encoding="utf-8"))
        cid = r["clip"]
        c = man["clips"][cid]
        assert cid not in eval_ids and c["clip_sha256"][:12] not in eval_sha12 and c["original_sha256"][:12] not in eval_sha12, cid
        t = json.loads((P716 / "teacher" / f"{cid}_o0.json").read_text(encoding="utf-8"))
        calls = r["tries"][-1]["calls"] if r["tries"] else []
        rc = next((c for c in calls if c["stage"] == "recipe" and c.get("ok")), None)
        kc = next((c for c in calls if c["stage"] == "ko" and c.get("ok")), None)
        if r["state"] != "ok" or not rc:
            dropped.append(dict(clip=cid, why="recipe_failed", state=r["state"])); continue
        clips.append(cid)
        rprompt = A.LEAN + "\n\n" + A.RECIPE.replace("{LOG}", A.log_text(t["rows"], r["seconds"], r["every"])).replace("{N}", str(r["seconds"]))
        add.append(dict(id=f"{cid}_recipe", clip=cid, kind="recipe", sheets=[], prompt=rprompt, target=dump(A.last_json(rc["text"])), n_rows=0))
        if not r["complete"] or not kc:
            dropped.append(dict(clip=cid, why="ko_failed_or_count_mismatch")); continue
        lines = "\n".join(f"{i + 1}. {(x.get('step') if isinstance(x, dict) else '') or ''}" for i, x in enumerate(r["recipe"])).strip()
        kprompt = A.LEAN + "\n\n" + A.KO.replace("{DISH}", "unknown").replace("{LINES}", lines)
        add.append(dict(id=f"{cid}_ko", clip=cid, kind="ko", sheets=[], prompt=kprompt, target=dump(A.last_json(kc["text"])), n_rows=0))
    body = dict(source="S15P31E109-731 teacher_group (Sonnet 5.5) + 716 teacher _o0 readings", clips=len(clips), eval_overlap=0,
                recipe_examples=sum(1 for x in add if x["kind"] == "recipe"), ko_examples=sum(1 for x in add if x["kind"] == "ko"),
                dropped=dropped, examples=add)
    s = json.dumps(body, ensure_ascii=False, indent=1)
    pathlib.Path(sys.argv[1]).write_text(s, encoding="utf-8")
    print("clips", len(clips), "recipe", body["recipe_examples"], "ko", body["ko_examples"], "dropped", len(dropped),
          "sha256", hashlib.sha256(s.encode()).hexdigest())


if __name__ == "__main__":
    main()
