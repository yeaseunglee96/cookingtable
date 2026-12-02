"""등록 E의 E1 채점용 라벨(모델 호출 없음): 모델이 new_object=true라 했는데 대상 이름이 직전 장면과 같으면, 대상 이름 끝에 구간 번호를 붙여
"바뀜"으로 보이게 한다(행위도 new_action으로 같은 방식). 결합식(375 lfuse)은 정확 문자열 바뀜을 쓰므로 이것으로 모델의 바뀜 표시가 경계 후보가 된다.

python mark_chg.py e1_e3 e2_e3 → runs/<갈래>x/<영상>/labels.json
"""
import json, pathlib, sys

HERE = pathlib.Path(__file__).resolve().parent


def main():
    for arm in sys.argv[1:]:
        n = 0
        for d in sorted((HERE / "runs" / arm).iterdir()):
            rows = json.loads((d / "labels.json").read_text(encoding="utf-8"))
            out, seg_o, seg_a, prev = [], 0, 0, None
            for r in rows:
                r = dict(r)
                if prev is not None:
                    if r.get("new_object") and r["object"] == prev["object"]:
                        seg_o += 1
                    if r.get("new_action") and (r["verb"], r["object"]) == (prev["verb"], prev["object"]):
                        seg_a += 1
                prev = dict(r)
                if seg_o:
                    r["object"] = f'{r["object"]} #{seg_o}'
                if seg_a:
                    r["verb"] = f'{r["verb"]} #{seg_a}'
                out.append(r)
            o = HERE / "runs" / (arm + "x") / d.name; o.mkdir(parents=True, exist_ok=True)
            (o / "labels.json").write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8"); n += 1
        print(arm, "videos", n)


if __name__ == "__main__":
    main()
