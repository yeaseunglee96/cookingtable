"""포드 안에서 27B 한 판(bf16·FP8·4비트)을 앱 처리 흐름 그대로 돌린다. 외부 API를 부르지 않는다(127.0.0.1의 vLLM만).

마디 4-7 run_pod.py의 (나) 27B 길(path_b)과 같은 일을 한다: 같은 app_flow.py(바이트 그대로 복사), 같은 요청(temperature 0, seed 0,
생각 끔, max_tokens 16000), 같은 단계(seq: 한 편씩 차례로 / conc: 23편 한꺼번에). 다른 점은 돌릴 영상을 고를 수 있는 것뿐이다.

python run_711.py --data <prep 출력 폴더> --out <결과 폴더> [--phases seq,conc] [--videos v1,v2]
"""
import argparse, base64, concurrent.futures as cf, json, pathlib, sys, time, urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import app_flow  # noqa: E402


def post(url, body, timeout=1800):
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode())


def ask(images, prompt):
    content = [{"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(b).decode()}} for b in images]
    content.append({"type": "text", "text": prompt})
    body = dict(model="q27", messages=[{"role": "user", "content": content}], temperature=0, seed=0,
                chat_template_kwargs={"enable_thinking": False}, max_tokens=16000)
    r = post("http://127.0.0.1:8100/v1/chat/completions", body)
    u = r.get("usage") or {}
    return r["choices"][0]["message"]["content"] or "", dict(model=r.get("model"), in_tokens=u.get("prompt_tokens"), out_tokens=u.get("completion_tokens"),
                                                             finish=r["choices"][0].get("finish_reason"))


def one(v, data):
    m = json.loads((data / "manifest.json").read_text(encoding="utf-8"))["videos"][v]
    fr = [(t, (data / "frames" / v / f"{t}.jpg").read_bytes()) for t in m["times"]]
    return app_flow.app_flow(ask, ask, fr, m["seconds"], m["every"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--phases", default="seq,conc"); ap.add_argument("--videos", default="")
    a = ap.parse_args()
    data, out = pathlib.Path(a.data), pathlib.Path(a.out)
    vids = list(json.loads((data / "manifest.json").read_text(encoding="utf-8"))["videos"])
    if a.videos:
        vids = [v for v in a.videos.split(",") if v in vids]
    for ph in a.phases.split(","):
        d = out / ph; d.mkdir(parents=True, exist_ok=True)
        t0 = time.time()

        def run(v):
            p = d / f"{v}.json"
            if p.exists():
                return
            s = time.time(); r = one(v, data); r.update(video=v, phase=ph, started=s, ended=time.time(), complete=app_flow.complete(r))
            p.write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")
            print(ph, v, r.get("state"), r["timing"].get("total_s"), flush=True)
        if ph == "seq":
            for v in vids:
                run(v)
        else:
            with cf.ThreadPoolExecutor(len(vids)) as ex:
                list(ex.map(run, vids))
        (out / f"{ph}_phase.json").write_text(json.dumps(dict(phase=ph, videos=len(vids), wall_s=round(time.time() - t0, 1), started=t0, ended=time.time())),
                                              encoding="utf-8")


if __name__ == "__main__":
    main()
