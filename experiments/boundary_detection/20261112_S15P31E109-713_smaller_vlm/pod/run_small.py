"""마디 4-13: 후보 모델 하나로 앱 흐름(판독 → 단계 묶기 → 한국어)을 23편에 돌린다. 외부 API를 부르지 않는다(127.0.0.1의 vLLM만).

python run_small.py --model <vLLM served name> --data <prep 출력 폴더> --out <결과 폴더> [--phases seq,conc]
마디 4-7의 run_pod.py (나) 27B 길과 같다. 다른 것은 모델 이름뿐이다:
  - 앱 흐름은 app_flow.app_flow(4-7과 같은 파일, 바이트 그대로 복사), 판독·단계 묶기·한국어 셋을 모두 같은 모델이 한다.
  - 요청 설정은 run_pod.chat_fn 그대로: 온도 0, 시드 0, chat_template_kwargs.enable_thinking=False, 최대 출력 16,000토큰.
seq: 한 편씩 차례로(채점과 한 편 처리 시간은 이것으로만), conc: 23편을 한꺼번에(시간당 편수만, 채점하지 않음).
"""
import argparse, concurrent.futures as cf, json, pathlib, sys, time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import app_flow  # noqa: E402
import run_pod  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True); ap.add_argument("--port", type=int, default=8100)
    ap.add_argument("--data", required=True); ap.add_argument("--out", required=True); ap.add_argument("--phases", default="seq,conc")
    a = ap.parse_args()
    data, out = pathlib.Path(a.data), pathlib.Path(a.out)
    ask = run_pod.chat_fn(a.port, a.model, max_tokens=16000)

    def one(v):
        m, fr = run_pod.load(data, v)
        return app_flow.app_flow(ask, ask, fr, m["seconds"], m["every"])

    vids = list(json.loads((data / "manifest.json").read_text(encoding="utf-8"))["videos"])
    for ph in a.phases.split(","):
        d = out / ph; d.mkdir(parents=True, exist_ok=True)
        t0 = time.time()

        def run(v):
            p = d / f"{v}.json"
            if p.exists():
                return
            s = time.time(); r = one(v); r.update(video=v, phase=ph, model=a.model, started=s, ended=time.time(), complete=app_flow.complete(r))
            p.write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")
            print(ph, v, r.get("state"), r["timing"].get("total_s"), flush=True)
        if ph == "seq":
            for v in vids:
                run(v)
        else:
            with cf.ThreadPoolExecutor(len(vids)) as ex:
                list(ex.map(run, vids))
        (out / f"{ph}_phase.json").write_text(json.dumps(dict(phase=ph, model=a.model, videos=len(vids), wall_s=round(time.time() - t0, 1), started=t0, ended=time.time())), encoding="utf-8")


if __name__ == "__main__":
    main()
