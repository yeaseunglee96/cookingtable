"""S15P31E109-807 측정 키트 2/2 (운영 Pod 안에서 실행): 같은 묶음 사진을 순차와 동시 N으로 vLLM에 보내 시간과 초별 판독을 비교한다.

앱(StepReader)과 같은 요청 본문을 쓴다: 지시문 = lean + "\n\n" + 앞 구간 판독(순차만) + 머리말 + read 지시문,
max_tokens 48000, temperature 0, seed 0, stream, enable_thinking false. 단계 묶기·한국어 이름 호출은 하지 않는다(시간의 1% 미만).
운영 앱 요청을 지키기 위해 모든 요청에 priority 10을 붙이고(앱은 0), 회차를 시작하기 전에 앱 활동 파일이 idle일 때까지 기다린다.
회차 도중 앱 요청이 보이면(busy) 진행 중인 배경 요청의 연결을 끊어 vLLM이 그 요청을 취소하게 하고, 그 회차는 버린 뒤
앱이 다시 조용해지면 처음부터 다시 한다(805 runner.py와 같은 양보, 2026-11-15 사용자 지시). --no-yield면 끊지 않고 overlapped 표시만 남긴다. <out>/STOP 파일이 있으면 다음 요청을 보내지 않고 멈춘다.
끝난 회차(<out>/<video>_<mode>.json)는 다시 실행하지 않는다.

python3 replay807.py --kit <키트 폴더> --out <결과 폴더> [--runs portrait:serial,portrait:2,portrait:4,landscape:serial,landscape:2,landscape:4]
키트: <kit>/<video>/meta.json, <kit>/<video>/sheets/<k>.jpg, <kit>/prompts/lean_instructions.txt, <kit>/prompts/prompt_v4f_e3.txt
"""
import argparse, base64, concurrent.futures as cf, http.client, json, pathlib, threading, time

UPSTREAM = ("127.0.0.1", 8101)
PRIORITY, QUIET, STALE = 10, 120, 120
ACTIVITY = "/dev/shm/robotable-app-activity.json"
PER_SHEET = 12
OPEN, OPEN_LOCK = set(), threading.Lock()   # 진행 중인 배경 요청의 연결: 양보할 때 모두 닫는다


class Yielded(Exception):
    """앱 요청이 와서 이 회차를 끊었다"""


def close_all():
    with OPEN_LOCK:
        conns = list(OPEN)
    for c in conns:
        try:
            c.sock and c.sock.close()
        except OSError:
            pass


def app_state(path=ACTIVITY, clock=time.time):
    """805 runner.py의 app_state와 같은 판정: ('busy'|'quiet'|'idle'|'unknown', 설명)"""
    try:
        d = json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
        inflight, last, written = int(d["inflight"]), float(d["last_activity"]), float(d["written_at"])
    except (OSError, ValueError, KeyError, TypeError):
        return "unknown", "활동 파일 없음 또는 형식 오류"
    t = clock()
    if t - written > STALE:
        return "unknown", f"활동 기록이 {t - written:.0f}초 동안 갱신되지 않음"
    if inflight > 0:
        return "busy", f"앱 요청 {inflight}건 처리 중"
    if t - last < QUIET:
        return "quiet", f"마지막 앱 요청 뒤 {t - last:.0f}초"
    return "idle", "앱 요청 없음"


def wait_idle(out):
    while True:
        if (out / "STOP").exists():
            raise SystemExit("STOP")
        s, why = app_state()
        if s == "idle":
            return
        print(time.strftime("%H:%M:%S"), "대기:", why, flush=True)
        time.sleep(15)


def model_name():
    c = http.client.HTTPConnection(*UPSTREAM, timeout=30)
    c.request("GET", "/v1/models")
    return json.loads(c.getresponse().read())["data"][0]["id"]


def last_json(text):
    """StepReader.lastJson과 같은 규칙: 읽은 객체 뒤에서 다시 찾고, 마지막으로 읽힌 객체를 쓴다"""
    best, i = None, text.find("{")
    while i >= 0:
        depth, in_str, j = 0, False, i
        while j < len(text):
            ch = text[j]
            if in_str:
                if ch == "\\":
                    j += 1
                elif ch == '"':
                    in_str = False
            elif ch == '"':
                in_str = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    try:
                        v = json.loads(text[i:j + 1])
                        if isinstance(v, dict):
                            best, i = v, j
                    except ValueError:
                        pass
                    break
            j += 1
        i = text.find("{", i + 1)
    return best


def log_text(rows, n, every=1):
    """StepReader.logText(rows, n, every)와 같은 문장"""
    lines, key, s, e, desc = [], None, 0, 0, ""
    for r in rows:
        t = int(r.get("t", 0))
        k = f'{r.get("verb", "")} {str(r.get("object", "")).lower().strip()}'
        if k == key and t == e:
            e = min(n, t + every)
            continue
        if key is not None:
            lines.append(f"{s}-{e} | {key} | {desc}")
        key, s, e, desc = k, t, min(n, t + every), r.get("desc", "")
    if key is not None:
        lines.append(f"{s}-{e} | {key} | {desc}")
    return "\n".join(lines)


def chunk_prompt(lean, read, times, n_sheets, context, every=1):
    """StepReader.chunkPrompt와 같은 문장"""
    head = (f"The {len(times)} frames are in the {n_sheets} attached images. Each image is a grid of {PER_SHEET}"
            " frames (4 columns x 3 rows, left to right, top to bottom); each frame has its timestamp in seconds written in yellow at its top-left corner.\n\n")
    return (lean + "\n\n" + context + head + read.replace("{N}", str(len(times))).replace("{EVERY}", str(every))
            .replace("{TIMESTAMPS}", ", ".join(str(t) for t in times)))


def ask(model, images, prompt):
    content = [{"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(b).decode()}} for b in images]
    content.append({"type": "text", "text": prompt})
    body = json.dumps({"model": model, "messages": [{"role": "user", "content": content}], "max_tokens": 48000, "temperature": 0, "seed": 0,
                       "stream": True, "stream_options": {"include_usage": True}, "chat_template_kwargs": {"enable_thinking": False},
                       "priority": PRIORITY}).encode()
    t0 = time.time(); first = None; text = []; usage = {}; finish = None
    c = http.client.HTTPConnection(*UPSTREAM, timeout=1800)
    with OPEN_LOCK:
        OPEN.add(c)
    try:
        return read_stream(c, body, t0)
    except (OSError, http.client.HTTPException, ValueError) as e:
        return {"ok": False, "aborted": True, "error": type(e).__name__, "s": time.time() - t0}
    finally:
        with OPEN_LOCK:
            OPEN.discard(c)
        c.close()


def read_stream(c, body, t0):
    first = None; text = []; usage = {}; finish = None
    c.request("POST", "/v1/chat/completions", body=body, headers={"Content-Type": "application/json"})
    r = c.getresponse()
    if r.status != 200:
        return {"ok": False, "status": r.status, "error": r.read()[:500].decode("utf-8", "replace"), "s": time.time() - t0}
    for raw in r:
        line = raw.decode("utf-8", "replace").strip()
        if not line.startswith("data:"):
            continue
        data = line[5:].strip()
        if data == "[DONE]":
            break
        j = json.loads(data)
        if j.get("usage"):
            usage = j["usage"]
        for ch in j.get("choices", []):
            piece = (ch.get("delta") or {}).get("content")
            if piece:
                if first is None:
                    first = time.time() - t0
                text.append(piece)
            if ch.get("finish_reason"):
                finish = ch["finish_reason"]
    return {"ok": True, "s": time.time() - t0, "first_token_s": first, "finish": finish, "usage": usage, "text": "".join(text)}


def run(kit, video, mode, out, model, lean, read, yield_on_app=True):
    meta = json.loads((kit / video / "meta.json").read_text(encoding="utf-8"))
    times, n = meta["times"], meta["frames"]
    sheets = [(kit / video / "sheets" / f"{k}.jpg").read_bytes() for k in range((n + PER_SHEET - 1) // PER_SHEET)]
    pieces = []
    for a, b in meta["chunks"]:
        pieces.append((times[a:b], sheets[a // PER_SHEET:(b + PER_SHEET - 1) // PER_SHEET]))
    wait_idle(out)
    busy_seen = []
    done, yielded = threading.Event(), threading.Event()

    def watch():
        while not done.wait(2):
            s, why = app_state()
            if s == "busy":
                busy_seen.append([time.time(), why])
                if yield_on_app and not yielded.is_set():
                    yielded.set()
                    close_all()
    threading.Thread(target=watch, daemon=True).start()
    t0 = time.time(); calls = [None] * len(pieces); rows = []
    if mode == "serial":
        for i, (ts, sh) in enumerate(pieces):
            if (out / "STOP").exists():
                raise SystemExit("STOP")
            if yielded.is_set():
                break
            ctx = "" if not rows else "Earlier observations from this same video, for continuity:\n" + log_text(rows[-48:], n) + "\n\n"
            calls[i] = ask(model, sh, chunk_prompt(lean, read, ts, len(sh), ctx))
            lab = last_json(calls[i].get("text", "")) or {}
            got = {int(r["t"]): r for r in lab.get("seconds", []) if isinstance(r, dict) and isinstance(r.get("t"), int)}
            rows += [got[t] for t in ts if t in got]
            print(video, mode, "piece", i, round(calls[i]["s"]), "s", calls[i].get("usage"), flush=True)
    else:
        with cf.ThreadPoolExecutor(int(mode)) as ex:
            def one(sh, prompt):
                if yielded.is_set():   # 양보한 뒤에는 아직 출발하지 않은 구간을 보내지 않는다
                    return {"ok": False, "aborted": True, "error": "yielded_before_start", "s": 0}
                return ask(model, sh, prompt)
            fs = {ex.submit(one, sh, chunk_prompt(lean, read, ts, len(sh), "")): i for i, (ts, sh) in enumerate(pieces)}
            for f in cf.as_completed(fs):
                calls[fs[f]] = f.result()
                print(video, mode, "piece", fs[f], round(calls[fs[f]]["s"]), "s", calls[fs[f]].get("usage"), flush=True)
        for i, (ts, _) in enumerate(pieces):
            lab = last_json(calls[i].get("text", "")) or {}
            got = {int(r["t"]): r for r in lab.get("seconds", []) if isinstance(r, dict) and isinstance(r.get("t"), int)}
            rows += [got[t] for t in ts if t in got]
    wall = time.time() - t0
    done.set()
    if yielded.is_set():
        raise Yielded(f"{video} {mode}: 앱 요청 {busy_seen[0][1] if busy_seen else ''} → {round(wall)}초에서 끊음")
    asked = set(times)
    missing = sorted(asked - {int(r["t"]) for r in rows})
    res = {"video": video, "mode": mode, "model": model, "wall_s": round(wall, 1), "frames": n, "pieces": len(pieces),
           "overlapped_app": bool(busy_seen), "app_busy_seen": busy_seen[:20], "missing_seconds": missing,
           "calls": [{k: v for k, v in c.items() if k != "text"} for c in calls], "texts": [c.get("text", "") for c in calls], "rows": rows,
           "utc_start": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t0))}
    (out / f"{video}_{mode}.json").write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
    print(video, mode, "wall", round(wall), "s missing", len(missing), "overlapped", bool(busy_seen), flush=True)


def compare(out):
    """같은 영상의 순차 결과와 각 동시 결과의 초별 (동사, 재료) 일치율"""
    summary = []
    for f in sorted(out.glob("*_serial.json")):
        base = json.loads(f.read_text(encoding="utf-8")); video = base["video"]
        ref = {int(r["t"]): (r.get("verb"), str(r.get("object", "")).lower().strip()) for r in base["rows"]}
        line = {"video": video, "serial_wall_s": base["wall_s"], "serial_overlapped": base["overlapped_app"], "vs": {}}
        for g in sorted(out.glob(f"{video}_*.json")):
            other = json.loads(g.read_text(encoding="utf-8"))
            if other["mode"] == "serial":
                continue
            got = {int(r["t"]): (r.get("verb"), str(r.get("object", "")).lower().strip()) for r in other["rows"]}
            both = [t for t in ref if t in got]
            line["vs"][other["mode"]] = {"wall_s": other["wall_s"], "speedup": round(base["wall_s"] / other["wall_s"], 2) if other["wall_s"] else None,
                                         "overlapped": other["overlapped_app"], "missing": len(other["missing_seconds"]),
                                         "verb_object_agree": round(sum(ref[t] == got[t] for t in both) / len(both), 4) if both else None,
                                         "verb_agree": round(sum(ref[t][0] == got[t][0] for t in both) / len(both), 4) if both else None}
        summary.append(line)
    (out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=1))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--kit", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--runs", default="portrait:serial,portrait:2,portrait:4,landscape:serial,landscape:2,landscape:4")
    ap.add_argument("--no-yield", action="store_true", help="앱 요청이 와도 끊지 않고 overlapped 표시만 남긴다")
    a = ap.parse_args()
    kit, out = pathlib.Path(a.kit), pathlib.Path(a.out); out.mkdir(parents=True, exist_ok=True)
    lean = (kit / "prompts" / "lean_instructions.txt").read_text(encoding="utf-8").strip()
    read = (kit / "prompts" / "prompt_v4f_e3.txt").read_text(encoding="utf-8")
    model = model_name()
    for spec in a.runs.split(","):
        video, mode = spec.split(":")
        if (out / f"{video}_{mode}.json").exists():
            print("건너뜀(끝난 회차):", spec); continue
        while True:
            try:
                run(kit, video, mode, out, model, lean, read, yield_on_app=not a.no_yield)
                break
            except Yielded as y:
                with open(out / "yields.log", "a", encoding="utf-8") as f:
                    f.write(time.strftime("%Y-%m-%dT%H:%M:%SZ ", time.gmtime()) + str(y) + chr(10))
                print("양보:", y, "- 앱이 조용해지면 이 회차를 다시 한다", flush=True)
    compare(out)


if __name__ == "__main__":
    main()
