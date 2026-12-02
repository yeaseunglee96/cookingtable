"""참고값: 동시 요청 4건일 때의 요청별 시간. 4-7 run_pod.py의 path_b(앱 흐름 그대로, 127.0.0.1:8100의 q27)를 4개 일꾼으로 23편에 돌린다.
채점하지 않는다. python conc4.py --data <사진 폴더> --out <결과 폴더>
"""
import argparse, concurrent.futures as cf, json, pathlib, sys, time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import app_flow  # noqa: E402
import run_pod as RP  # noqa: E402

ap = argparse.ArgumentParser(); ap.add_argument("--data", required=True); ap.add_argument("--out", required=True)
a = ap.parse_args(); data, out = pathlib.Path(a.data), pathlib.Path(a.out); out.mkdir(parents=True, exist_ok=True)
vids = list(json.loads((data / "manifest.json").read_text(encoding="utf-8"))["videos"])
t0 = time.time()


def run(v):
    s = time.time(); r = RP.path_b(v, data, ""); r.update(video=v, phase="conc4", started=s, ended=time.time(), complete=app_flow.complete(r))
    (out / f"{v}.json").write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")
    print("conc4", v, r.get("state"), r["timing"].get("total_s"), flush=True)


with cf.ThreadPoolExecutor(4) as ex:
    list(ex.map(run, vids))
(out.parent / "conc4_phase.json").write_text(json.dumps(dict(phase="conc4", workers=4, videos=len(vids), wall_s=round(time.time() - t0, 1))), encoding="utf-8")
