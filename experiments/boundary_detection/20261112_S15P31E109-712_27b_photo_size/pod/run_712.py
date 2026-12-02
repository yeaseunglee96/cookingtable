"""포드 안에서 한 길(variant)을 23편에 한 편씩 차례로 돌린다. 외부 API를 부르지 않는다(127.0.0.1:8100의 vLLM만).

python run_712.py --variant g6|g4|s1 --data <4-7 입력 사진 폴더(data.tar를 푼 곳)> --out <결과 폴더>
결과: <out>/<variant>/seq/<영상>.json, <out>/<variant>/seq_phase.json
모델 부르기(chat_fn)는 4-7 run_pod.py와 같다(온도 0, 시드 0, 생각 끔, 최대 출력 16,000토큰, 모델 이름 q27).
"""
import argparse, base64, json, pathlib, sys, time, urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import app_flow, variants  # noqa: E402


def post(url, body, timeout=1800):
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode())


def chat_fn(port=8100, model="q27", max_tokens=16000):
    def ask(images, prompt):
        content = [{"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(b).decode()}} for b in images]
        content.append({"type": "text", "text": prompt})
        body = dict(model=model, messages=[{"role": "user", "content": content}], temperature=0, seed=0,
                    chat_template_kwargs={"enable_thinking": False}, max_tokens=max_tokens)
        r = post(f"http://127.0.0.1:{port}/v1/chat/completions", body)
        u = r.get("usage") or {}
        return r["choices"][0]["message"]["content"] or "", dict(model=r.get("model"), in_tokens=u.get("prompt_tokens"), out_tokens=u.get("completion_tokens"),
                                                                 finish=r["choices"][0].get("finish_reason"))
    return ask


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--variant", required=True, choices=["g6", "g4", "s1"]); ap.add_argument("--data", required=True); ap.add_argument("--out", required=True)
    a = ap.parse_args()
    data = pathlib.Path(a.data); d = pathlib.Path(a.out) / a.variant / "seq"; d.mkdir(parents=True, exist_ok=True)
    man = json.loads((data / "manifest.json").read_text(encoding="utf-8"))["videos"]
    ask = chat_fn()
    t0 = time.time()
    for v, m in man.items():
        p = d / f"{v}.json"
        if p.exists():
            continue
        fr = [(t, (data / "frames" / v / f"{t}.jpg").read_bytes()) for t in m["times"]]
        s = time.time()
        r = variants.flow(ask, ask, fr, m["seconds"], a.variant, m["every"])
        r.update(video=v, phase="seq", started=s, ended=time.time(), complete=app_flow.complete(r))
        p.write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")
        rd = [c for c in r["calls"] if c["stage"] == "read"]
        print(a.variant, v, r.get("state"), r["timing"]["total_s"], (rd[0].get("meta") if rd else None), flush=True)
    (d.parent / "seq_phase.json").write_text(json.dumps(dict(variant=a.variant, videos=len(man), wall_s=round(time.time() - t0, 1), started=t0, ended=time.time())), encoding="utf-8")


if __name__ == "__main__":
    main()
