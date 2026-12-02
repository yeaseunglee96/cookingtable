"""포드 안에서 (가) 2B 길 또는 (나) 27B 길을 23편에 돌린다. 외부 API를 부르지 않는다(127.0.0.1의 vLLM·처리기만).

python run_pod.py --path a|b --data <prep 출력 폴더> --out <결과 폴더> [--key <처리기 비밀 값 파일>]
단계 1 seq : 영상을 한 편씩 차례로(한 편이 혼자 처리될 때의 시간). 채점은 이 결과로만 한다.
단계 2 conc: 23편을 한꺼번에 보내 다 끝날 때까지의 벽시계 시간(포드 하나가 시간당 몇 편을 처리하나). 채점하지 않는다.
(가): 처리기 POST /v1/process(사진 전부, 구간 없음) → 읽은 줄(t, 동작 verb, object = 고른 재료(없으면 동작 판독의 대상), desc)
      → 앱의 단계 묶기·한국어 지시문을 같은 포드의 기본 2B(FP8, 어댑터 없음, 처리기의 동작 서버 base2b)에 보낸다.
(나): 앱 지시문 그대로(묶음 사진 → 판독 → 단계 묶기 → 한국어)를 Qwen3.5-27B(vLLM, 포트 8100)에 보낸다.
"""
import argparse, base64, concurrent.futures as cf, json, pathlib, sys, time, urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import app_flow  # noqa: E402


def post(url, body, timeout=1800, headers=None):
    h = {"Content-Type": "application/json"}; h.update(headers or {})
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers=h)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode())


def chat_fn(port, model, max_tokens=None):
    def ask(images, prompt):
        content = [{"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(b).decode()}} for b in images]
        content.append({"type": "text", "text": prompt})
        body = dict(model=model, messages=[{"role": "user", "content": content}], temperature=0, seed=0,
                    chat_template_kwargs={"enable_thinking": False})
        if max_tokens:
            body["max_tokens"] = max_tokens
        r = post(f"http://127.0.0.1:{port}/v1/chat/completions", body)
        u = r.get("usage") or {}
        return r["choices"][0]["message"]["content"] or "", dict(model=r.get("model"), in_tokens=u.get("prompt_tokens"), out_tokens=u.get("completion_tokens"),
                                                                 finish=r["choices"][0].get("finish_reason"))
    return ask


def load(data, v):
    m = json.loads((data / "manifest.json").read_text(encoding="utf-8"))["videos"][v]
    return m, [(t, (data / "frames" / v / f"{t}.jpg").read_bytes()) for t in m["times"]]


def path_a(v, data, key):
    m, fr = load(data, v)
    t0 = time.monotonic(); calls = []
    body = dict(video_id=v, every=m["every"], frames=[dict(t=t, jpeg_b64=base64.b64encode(b).decode()) for t, b in fr])
    try:
        P = post("http://127.0.0.1:8000/v1/process", body, headers={"Authorization": "Bearer " + key})
        calls.append(dict(stage="processor", ok=True, s=round(time.monotonic() - t0, 2), timing_ms=P.get("timing_ms"), usage=P.get("usage"), errors=P.get("errors")))
    except Exception as e:
        calls.append(dict(stage="processor", ok=False, s=round(time.monotonic() - t0, 2), err=f"{type(e).__name__}: {e}"[:500]))
        return dict(state="processor_failed", calls=calls, timing=dict(total_s=round(time.monotonic() - t0, 2)))
    seg_ing = {float(s["t"]): s.get("ingredient") or "" for s in P.get("segments") or []}
    rows = []
    for f in P["frames"]:
        if f.get("read_failed"):
            continue
        ing = seg_ing.get(float(f["t"]), "")
        obj = ing if ing not in ("", "none", "other") else (f.get("object") or "")
        desc = " ".join(x for x in (f.get("verb") or "", f.get("object") or "") if x) + (f" ({f['state']})" if f.get("state") else "")
        rows.append(dict(t=int(f["t"]), verb=f.get("verb") or "", object=obj, desc=desc, ingredient=ing, action_object=f.get("object") or ""))
    t1 = time.monotonic()
    res = app_flow.after_read(chat_fn(8002, "base2b"), rows, len(fr), m["seconds"], m["every"], calls)
    res.update(calls=calls, n_frames=len(fr), seconds=m["seconds"], every=m["every"], ingredients_list=P.get("ingredients"), processor_version=P.get("version"),
               timing=dict(processor_s=round(t1 - t0, 2), group_name_s=round(time.monotonic() - t1, 2), total_s=round(time.monotonic() - t0, 2)))
    return res


def path_b(v, data, key):
    m, fr = load(data, v)
    ask = chat_fn(8100, "q27", max_tokens=16000)
    return app_flow.app_flow(ask, ask, fr, m["seconds"], m["every"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--path", required=True); ap.add_argument("--data", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--key", default=""); ap.add_argument("--phases", default="seq,conc")
    a = ap.parse_args()
    data, out = pathlib.Path(a.data), pathlib.Path(a.out)
    key = pathlib.Path(a.key).read_text().strip() if a.key else ""
    fn = {"a": path_a, "b": path_b}[a.path]
    vids = list(json.loads((data / "manifest.json").read_text(encoding="utf-8"))["videos"])
    for ph in a.phases.split(","):
        d = out / ph; d.mkdir(parents=True, exist_ok=True)
        t0 = time.time()
        def run(v):
            p = d / f"{v}.json"
            if p.exists():
                return
            s = time.time(); r = fn(v, data, key); r.update(video=v, phase=ph, started=s, ended=time.time(), complete=app_flow.complete(r))
            p.write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")
            print(ph, v, r.get("state"), r["timing"].get("total_s"), flush=True)
        if ph == "seq":
            for v in vids:
                run(v)
        else:
            with cf.ThreadPoolExecutor(len(vids)) as ex:
                list(ex.map(run, vids))
        (out / f"{ph}_phase.json").write_text(json.dumps(dict(phase=ph, videos=len(vids), wall_s=round(time.time() - t0, 1), started=t0, ended=time.time())), encoding="utf-8")


if __name__ == "__main__":
    main()
