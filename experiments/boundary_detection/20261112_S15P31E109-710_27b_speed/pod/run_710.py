"""마디 4-10: 27B 길(마디 4-7 (나))의 판독을 4묶음 동시로 나누고, 출력 형식을 줄이고, 생각을 켜 본다. 외부 API를 부르지 않는다(127.0.0.1의 vLLM만).

python run_710.py --data <data.tar를 푼 폴더> --out <결과 폴더> --plan a:seq,b:seq,a:conc,b:conc,c:seq,c:conc
길(정의는 PREREG.md 3절):
  a = 4묶음 동시 판독(앱 판독 지시문·JSON 그대로) → 4-7과 같은 단계 묶기 → 한국어. 생각 끔.
  b = a + 판독 출력을 "t|verb|object|desc" 줄로 받아 앱 형식 {"seconds":[...]}로 바꾼다. 생각 끔.
  c = a와 b 가운데 seq 편당 시간 가운데 값이 작은 쪽(같으면 b)에 생각을 켠다(세 호출 모두).
단계: seq = 한 편씩 차례로(채점·편당 시간), conc = 23편을 한꺼번에(시간당 처리 편수, 채점 안 함).
app_flow.py와 app_prompts/의 앱 지시문 4개는 마디 4-7(master 74d568a51a)의 파일을 바이트 그대로 복사했다.
"""
import argparse, base64, concurrent.futures as cf, json, math, pathlib, re, statistics, sys, time, urllib.request

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import app_flow as AF  # noqa: E402

K = 4                      # 한 영상의 사진을 나누는 묶음 수
MAX_TOKENS = 16000         # 4-7 (나)와 같다
SHORT = (HERE / "app_prompts" / "prompt_v4f_e3_short.txt").read_bytes().decode("utf-8").replace("\r\n", "\n")
LEAN_SHORT = AF.LEAN.replace("Reply with exactly the JSON the user asks for and nothing else.",
                             "Reply with exactly the lines the user asks for and nothing else.")
assert LEAN_SHORT != AF.LEAN


def post(url, body, timeout=1800):
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode())


def chat_fn(think):
    """4-7 run_pod.chat_fn과 같고 enable_thinking만 길에 따라 바꾼다. 생각 글은 답에서 떼어 낸다."""
    def ask(images, prompt):
        content = [{"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(b).decode()}} for b in images]
        content.append({"type": "text", "text": prompt})
        body = dict(model="q27", messages=[{"role": "user", "content": content}], temperature=0, seed=0,
                    chat_template_kwargs={"enable_thinking": bool(think)}, max_tokens=MAX_TOKENS)
        r = post("http://127.0.0.1:8100/v1/chat/completions", body)
        msg = r["choices"][0]["message"]; u = r.get("usage") or {}
        text = msg.get("content") or ""
        think_chars = len(msg.get("reasoning_content") or msg.get("reasoning") or "")
        if "</think>" in text:
            think_chars += len(text.split("</think>")[0]); text = text.split("</think>")[-1]
        return text, dict(model=r.get("model"), in_tokens=u.get("prompt_tokens"), out_tokens=u.get("completion_tokens"),
                          finish=r["choices"][0].get("finish_reason"), think=bool(think), think_chars=think_chars)
    return ask


LINE = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*\|([^|]*)\|([^|]*)(?:\|(.*))?$")


def parse_lines(text):
    """짧은 형식 → 앱 판독 답과 같은 꼴 {"seconds": [{t, verb, object, desc}]}. 형식에 맞는 줄이 없으면 None."""
    rows = []
    for line in (text or "").splitlines():
        m = LINE.match(line.strip().strip("`"))
        if m:
            t = float(m.group(1)); t = int(t) if t == int(t) else t
            rows.append(dict(t=t, verb=m.group(2).strip(), object=m.group(3).strip(), desc=(m.group(4) or "").strip()))
    return {"seconds": rows} if rows else None


def call_parse(ask, stage, images, prompt, calls, parse):
    """app_flow.call과 같고 답 읽는 함수만 넘겨받는다."""
    t0 = time.monotonic()
    try:
        text, meta = ask(images, prompt)
        v = parse(text or "")
        calls.append(dict(stage=stage, ok=v is not None, s=round(time.monotonic() - t0, 2), meta=meta, text=text))
        return v
    except Exception as e:
        calls.append(dict(stage=stage, ok=False, s=round(time.monotonic() - t0, 2), err=f"{type(e).__name__}: {e}"[:500]))
        return None


def split(frames):
    """묶음 나누기: 시각 순 사진을 앞에서부터 ceil(N/4)장씩 이어 붙은 묶음으로 자른다(마지막 묶음이 짧을 수 있다)."""
    size = math.ceil(len(frames) / K)
    return [frames[i:i + size] for i in range(0, len(frames), size)]


def read_short_prompt(times, n_sheets, every):
    head = (f"The {len(times)} frames are in the {n_sheets} attached images. Each image is a grid of {AF.PER_SHEET}"
            " frames (4 columns x 3 rows, left to right, top to bottom); each frame has its timestamp in seconds written in yellow at its top-left corner.\n\n")
    return LEAN_SHORT + "\n\n" + head + SHORT.replace("{N}", str(len(times))).replace("{EVERY}", str(every)).replace("{TIMESTAMPS}", ", ".join(str(t) for t in times))


def read_chunked(ask, frames, every, short, calls):
    """묶음마다 앱과 같은 방식으로 묶음 사진·지시문을 만들어 동시에 보내고, 묶음 순서대로 줄을 잇는다.
    잇기: 각 묶음 답에서 그 묶음의 시각에 있는 줄만 남기고, 같은 시각은 처음 것만 쓴다. 그 뒤는 앱과 같다
    (logText가 시각이 이어지고 동작·대상이 같은 줄을 묶음 경계를 넘어 하나로 합친다)."""
    parts = split(frames)

    def one(i, part):
        sh = AF.sheets(part); times = [t for t, _ in part]
        prompt = (read_short_prompt if short else AF.read_prompt)(times, len(sh), every)
        local = []
        v = call_parse(ask, f"read{i}", sh, prompt, local, parse_lines if short else AF.last_json)
        keep = {AF._as_int(t) for t in times}
        rows = [r for r in AF.rows_of(v) if AF._as_int(r.get("t")) in keep]
        return rows, local, len(sh)

    with cf.ThreadPoolExecutor(len(parts)) as ex:
        got = list(ex.map(lambda x: one(*x), enumerate(parts)))
    rows, seen, n_sheets = [], set(), 0
    for rs, local, ns in got:
        calls.extend(local); n_sheets += ns
        for r in rs:
            t = AF._as_int(r.get("t"))
            if t not in seen:
                seen.add(t); rows.append(r)
    return rows, n_sheets, len(parts)


def run_video(path_cfg, v, data):
    man = json.loads((data / "manifest.json").read_text(encoding="utf-8"))["videos"][v]
    frames = [(t, (data / "frames" / v / f"{t}.jpg").read_bytes()) for t in man["times"]]
    ask = chat_fn(path_cfg["think"])
    calls = []; t0 = time.monotonic()
    rows, n_sheets, n_parts = read_chunked(ask, frames, man["every"], path_cfg["short"], calls)
    t1 = time.monotonic()
    res = AF.after_read(ask, rows, len(frames), man["seconds"], man["every"], calls)
    res.update(calls=calls, n_frames=len(frames), n_sheets=n_sheets, n_parts=n_parts, seconds=man["seconds"], every=man["every"], cfg=path_cfg,
               timing=dict(read_s=round(t1 - t0, 2), group_name_s=round(time.monotonic() - t1, 2), total_s=round(time.monotonic() - t0, 2)))
    return res


def choose_c(out):
    """(다)가 생각을 켤 쪽: (가)·(나)의 seq 편당 시간 가운데 값이 작은 쪽, 같으면 (나). 23편을 다 끝낸 쪽만 후보."""
    med = {}
    for p in ("a", "b"):
        fs = list((out / p / "seq").glob("*.json"))
        if len(fs) == 23:
            med[p] = statistics.median(json.loads(f.read_text(encoding="utf-8"))["timing"]["total_s"] for f in fs)
    base = "b" if "b" in med and ("a" not in med or med["b"] <= med["a"]) else ("a" if "a" in med else "b")
    ch = dict(base=base, medians=med, rule="seq 가운데 값이 작은 쪽, 같으면 b, 23편 끝낸 쪽만")
    (out / "c_choice.json").write_text(json.dumps(ch, ensure_ascii=False), encoding="utf-8")
    return ch


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--plan", default="a:seq,b:seq,a:conc,b:conc,c:seq,c:conc")
    a = ap.parse_args()
    data, out = pathlib.Path(a.data), pathlib.Path(a.out)
    vids = list(json.loads((data / "manifest.json").read_text(encoding="utf-8"))["videos"])
    cfgs = {"a": dict(path="a", short=False, think=False), "b": dict(path="b", short=True, think=False)}
    for step in a.plan.split(","):
        p, ph = step.split(":")
        if p == "c" and "c" not in cfgs:
            ch = choose_c(out); cfgs["c"] = dict(path="c", short=cfgs[ch["base"]]["short"], think=True, base=ch["base"])
            print("c base", ch, flush=True)
        cfg = cfgs[p]; d = out / p / ph; d.mkdir(parents=True, exist_ok=True)
        t0 = time.time()

        def run(v):
            f = d / f"{v}.json"
            if f.exists():
                return
            s = time.time(); r = run_video(cfg, v, data)
            r.update(video=v, phase=ph, started=s, ended=time.time(), complete=AF.complete(r))
            f.write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")
            print(p, ph, v, r.get("state"), r["timing"]["total_s"], flush=True)
        if ph == "seq":
            for v in vids:
                run(v)
        else:
            with cf.ThreadPoolExecutor(len(vids)) as ex:
                list(ex.map(run, vids))
        (out / p / f"{ph}_phase.json").write_text(json.dumps(dict(path=p, phase=ph, videos=len(vids), wall_s=round(time.time() - t0, 1),
                                                                   started=t0, ended=time.time(), cfg=cfg)), encoding="utf-8")


if __name__ == "__main__":
    main()
