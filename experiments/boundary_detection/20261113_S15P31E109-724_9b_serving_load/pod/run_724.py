"""마디 4-17: Qwen3.5-9B로 앱 흐름(판독 → 단계 묶기 → 한국어)을 23편에 돌린다. 외부 API를 부르지 않는다(127.0.0.1의 vLLM만).

마디 4-13 run_small.py와 같은 요청이다(4-7 run_pod.chat_fn, app_flow.app_flow를 바이트 그대로 복사해 씀:
온도 0, 시드 0, 생각 끔, 최대 출력 16,000토큰). 다른 것은 단계 이름과 동시 처리 수뿐이다.
python run_724.py --data <prep 폴더> --out <결과 폴더> --phases seq_r2,conc2,conc4,conc8
  seq_*  : 23편을 한 편씩 차례로(흔들림·한 편 처리 시간)
  concK  : 23편을 동시에 K건씩(요청 하나가 끝나면 다음 영상을 보낸다). 요청별 처리 시간 = 그 영상의 묶음 사진 만들기부터 한국어 답까지
"""
import argparse, concurrent.futures as cf, json, pathlib, sys, time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import app_flow  # noqa: E402
import run_pod  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="q9"); ap.add_argument("--port", type=int, default=8100)
    ap.add_argument("--data", required=True); ap.add_argument("--out", required=True); ap.add_argument("--phases", required=True)
    a = ap.parse_args()
    data, out = pathlib.Path(a.data), pathlib.Path(a.out)
    ask = run_pod.chat_fn(a.port, a.model, max_tokens=16000)

    def one(v):
        m, fr = run_pod.load(data, v)
        return app_flow.app_flow(ask, ask, fr, m["seconds"], m["every"])

    vids = list(json.loads((data / "manifest.json").read_text(encoding="utf-8"))["videos"])
    for ph in a.phases.split(","):
        d = out / ph; d.mkdir(parents=True, exist_ok=True)
        k = 1 if ph.startswith("seq") else int(ph[len("conc"):])
        t0 = time.time()

        def run(v):
            p = d / f"{v}.json"
            if p.exists():
                return
            s = time.time()
            try:
                r = one(v)
            except Exception as e:  # 실패도 기록한다
                r = dict(state="error", error=f"{type(e).__name__}: {e}"[:500], timing=dict(total_s=round(time.time() - s, 2)))
            r.update(video=v, phase=ph, concurrency=k, model=a.model, started=s, ended=time.time(), complete=app_flow.complete(r))
            p.write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")
            print(ph, v, r.get("state"), r["timing"].get("total_s"), flush=True)
        with cf.ThreadPoolExecutor(k) as ex:
            list(ex.map(run, vids))
        (out / f"{ph}_phase.json").write_text(json.dumps(dict(phase=ph, concurrency=k, model=a.model, videos=len(vids), wall_s=round(time.time() - t0, 1),
                                                              started=t0, ended=time.time())), encoding="utf-8")


if __name__ == "__main__":
    main()
