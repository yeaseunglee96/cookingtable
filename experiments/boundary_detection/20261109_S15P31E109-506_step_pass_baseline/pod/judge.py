"""vLLM 서버에 '사람이 이 단계를 끝냈는가'를 묻고 예 확률을 저장한다. 입력은 그 시점까지의 프레임 8장뿐이다.
python judge.py --queries queries.json --frames <폴더> --model <서버 모델 이름> --out out/<이름>.jsonl [--in300]"""
import argparse, base64, json, math, pathlib, sys, threading, time
from concurrent.futures import ThreadPoolExecutor

import requests

ap = argparse.ArgumentParser(); ap.add_argument("--queries"); ap.add_argument("--frames"); ap.add_argument("--model"); ap.add_argument("--out"); ap.add_argument("--in300", action="store_true"); ap.add_argument("--workers", type=int, default=16); ap.add_argument("--deadline-s", type=int, default=2400); a = ap.parse_args()
Q = json.load(open(a.queries)); Q = [q for q in Q if q["in300"]] if a.in300 else Q
F = pathlib.Path(a.frames); done = set(); out = pathlib.Path(a.out); out.parent.mkdir(parents=True, exist_ok=True)
if out.exists():
    done = {json.loads(l)["q"] for l in out.read_text().splitlines() if l.strip()}
Q = [q for q in Q if q["q"] not in done]; lock = threading.Lock(); f = out.open("a"); t0 = time.monotonic(); n = [0, 0]
PROMPT = "These are 8 video frames in time order, ending now. Recipe step: {d}\nHas the person finished this step? Answer only Yes or No."


def frame(rid, t):
    p = F / rid / f"{t:05d}.jpg"
    return base64.b64encode(p.read_bytes()).decode() if p.exists() else None


def run(q):
    if time.monotonic() - t0 > a.deadline_s:
        return
    imgs = [frame(q["rid"], t) for t in range(q["t"] - 7, q["t"] + 1) if t >= 0]; imgs = [i for i in imgs if i]
    if not imgs:
        return
    c = [{"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + i}} for i in imgs] + [{"type": "text", "text": PROMPT.format(d=q["desc"])}]
    row = dict(q=q["q"], p=None)
    for _ in range(2):
        try:
            r = requests.post("http://127.0.0.1:8000/v1/chat/completions", timeout=180, json=dict(model=a.model, temperature=0, max_tokens=1, logprobs=True, top_logprobs=10, seed=0, messages=[{"role": "user", "content": c}], chat_template_kwargs={"enable_thinking": False}))
            if r.status_code == 200:
                top = r.json()["choices"][0]["logprobs"]["content"][0]["top_logprobs"]; y = sum(math.exp(x["logprob"]) for x in top if x["token"].strip().lower() == "yes"); no = sum(math.exp(x["logprob"]) for x in top if x["token"].strip().lower() == "no")
                row = dict(q=q["q"], p=y / (y + no) if y + no else None, text=r.json()["choices"][0]["message"]["content"]); break
            row["err"] = r.text[:150]
        except Exception as e:
            row["err"] = repr(e)[:150]
    with lock:
        f.write(json.dumps(row) + "\n"); f.flush(); n[0] += 1; n[1] += row["p"] is None
        if n[0] % 500 == 0:
            print(n, round(time.monotonic() - t0), flush=True)


with ThreadPoolExecutor(a.workers) as p:
    list(p.map(run, Q))
print("done", n, round(time.monotonic() - t0), flush=True)
