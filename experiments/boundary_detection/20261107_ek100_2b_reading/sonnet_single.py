"""추가 등록 4: 앱과 같은 Sonnet·같은 판독 지시문(app-service resources/read)에 장면을 격자 대신 한 장씩 보낸다. 앱 코드는 바꾸지 않는다.

python sonnet_single.py dev|locked   → runs/sonnet_single_raw/<영상>/call*.json, runs/sonnet_single/<영상>/labels.json
- 간격: 앱 readEvery와 같음(3초, 8분 넘는 영상은 6초). 장면: 1초 448px 장면 그대로.
- API 한 요청 이미지 100장 제한 때문에 80장을 넘으면 같은 크기로 나눠 여러 번 부른다(나눈 호출 사이 문맥 넘김 없음).
- 모델·설정: 서버와 같게 claude-sonnet-5-5, effort medium, max_tokens 32000(스트리밍). 키는 환경 변수에서만 읽는다.
"""
import base64, json, math, pathlib, re, sys, time
from concurrent.futures import ThreadPoolExecutor
import anthropic

HERE = pathlib.Path(__file__).resolve().parent
RES = pathlib.Path(r"C:/Users/rlead/Desktop/git/robotable_hj_workspace/youtube_e2e/services/app-service/src/main/resources/read")
FR = pathlib.Path(r"C:/Users/rlead/Desktop/git/robotable_hj_workspace/local-data/ek100_work/frames_1fps_448")
LEAN = (RES / "lean_instructions.txt").read_text(encoding="utf-8").strip()
READ = (RES / "prompt_v4f_e3.txt").read_text(encoding="utf-8")
man = json.loads((HERE / "pod" / "ek_manifest.json").read_text(encoding="utf-8"))["clips"]
client = anthropic.Anthropic()
E1 = "--every1" in sys.argv
KIND = "sonnet_single_e1" if E1 else "sonnet_single"


def read_every(n):
    e = max(3, math.ceil(n / 160 / 3) * 3); return e if e <= 12 else 0


def last_json(text):
    for m in reversed(list(re.finditer(r"\{", text))):
        try:
            return json.loads(text[m.start():text.rindex("}") + 1])
        except Exception:
            continue
    return None


def call(v, times, every, k, raw):
    p = raw / f"call{k}.json"
    if p.exists():
        return json.loads(p.read_text(encoding="utf-8"))
    head = f"The {len(times)} frames are attached as {len(times)} separate images in time order; the line before each image gives its timestamp in seconds.\n\n"
    prompt = LEAN + "\n\n" + head + READ.replace("{N}", str(len(times))).replace("{EVERY}", str(every)).replace("{TIMESTAMPS}", ", ".join(map(str, times)))
    content = []
    for t in times:
        content.append({"type": "text", "text": f"second {t}"})
        content.append({"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                                    "data": base64.standard_b64encode((FR / v / f"{t:05d}.jpg").read_bytes()).decode()}})
    content.append({"type": "text", "text": prompt})
    t0 = time.time()
    with client.messages.stream(model="claude-sonnet-5-5", max_tokens=32000, output_config={"effort": "medium"},
                                messages=[{"role": "user", "content": content}]) as s:
        m = s.get_final_message()
    text = "".join(b.text for b in m.content if b.type == "text")
    rec = dict(video=v, k=k, times=times, model=m.model, stop=m.stop_reason, input_tokens=m.usage.input_tokens, output_tokens=m.usage.output_tokens,
               wall_s=round(time.time() - t0, 2), text=text)
    p.write_text(json.dumps(rec, ensure_ascii=False), encoding="utf-8")
    return rec


def one(v):
    raw = HERE / "runs" / f"{KIND}_raw" / v; raw.mkdir(parents=True, exist_ok=True)
    n = int(man[v]["seconds"]); every = 1 if E1 else read_every(n)
    times = [t for t in range(0, n, every) if (FR / v / f"{t:05d}.jpg").exists()]
    parts = math.ceil(len(times) / 80); size = math.ceil(len(times) / parts)
    rows, recs = [], []
    for k in range(parts):
        rec = call(v, times[k * size:(k + 1) * size], every, k, raw); recs.append(rec)
        val = last_json(rec["text"]) or {}
        rows += [dict(t=int(r["t"]), verb=r.get("verb") or "none", object=r.get("object") or "", desc=r.get("desc") or "")
                 for r in val.get("seconds", []) if isinstance(r, dict) and "t" in r]
    d = HERE / "runs" / KIND / v; d.mkdir(parents=True, exist_ok=True)
    (d / "labels.json").write_text(json.dumps(sorted(rows, key=lambda x: x["t"]), ensure_ascii=False), encoding="utf-8")
    print(v, every, len(times), "calls", parts, "rows", len(rows), "in", sum(r["input_tokens"] for r in recs), "out", sum(r["output_tokens"] for r in recs),
          recs[0]["model"], recs[0]["stop"], flush=True)


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "--every1"]
    if args[0] == "stable_dev":   # 371 고정 시점 개발 11구간(영상 이름에 _s가 붙은 개발 구간)
        vids = [v for v, c in man.items() if c["split"] == "dev" and "_s" in v]
    else:
        vids = [v for v, c in man.items() if c["split"] == args[0]] if args[0] in ("dev", "locked") else args
    with ThreadPoolExecutor(4) as ex:
        list(ex.map(one, vids))
