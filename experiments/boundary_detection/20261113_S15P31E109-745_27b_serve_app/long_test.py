"""마디 4-23(S15P31E109-745) 긴 영상 시험(조율 세션 15:55 지시: 앱 영상 최소 10분).
23편(채점용 잠금 영상, 판독 시험에만 씀) 가운데 서로 다른 영상을 이어 붙여 약 10분·약 20분 영상을 만들고, 1초 간격 사진으로
  single: 판독 한 번(묶음 사진 전부) → 단계 묶기 → 한국어 이름  (앱 흐름 그대로)
  chunk : 5분(300초)씩 나눠 판독. 둘째 덩어리부터 지시문 앞에 PREFIX + 앞 덩어리들에서 읽은 줄(log_text 꼴)을 붙인다. 지시문 본문은 그대로.
          줄을 이어 붙여 단계 묶기·한국어 이름은 영상 전체로 한 번씩.
이어 붙이기: 사진만 잇는다(영상 파일은 만들지 않음). 둘째 영상의 사진 시각은 앞 영상 길이만큼 민다. 사진은 smoke.py frames_1s()로 이 PC에서 뽑은 것
(4-7 prep_frames.one: 긴 변 1280, JPEG 품질 15). 묶음 사진은 app_flow.sheets(12장, 칸 가로 448).

python long_test.py --base <직통 .../v1> --key-file <키> --cache <smoke_cache> --set 10|20 --mode single|chunk --max-tokens N --out <json> [--compare <single json>]
"""
import argparse, base64, json, pathlib, re, sys, time, urllib.request

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "20261112_S15P31E109-701_apifree_pipeline" / "pod"))
import app_flow  # noqa: E402

MODEL = "q27-745"
SETS = {"10": ["sha256-ca2f567d41c9", "sha256-cb17d5707819"],                          # 430 + 205 = 635초
        "20": ["sha256-a4662d08597e", "sha256-aa528944a4a3", "sha256-d9d173a08b13"]}   # 419 + 395 + 363 = 1177초
CHUNK = 300
PREFIX = ("Context: the lines below were already read from the earlier part of this same video (seconds {A}-{B}). "
          "They are for continuity only; read and answer only the frames attached now.\n{LOG}\n\n")


def ask_fn(base, key, max_tokens, stream=False):
    """stream=True면 "stream": true로 받아 60초마다 받은 줄 수("t": 개수)와 마지막 초를 찍는다(조율 세션 16:00 지시: 중간 진행 보고)."""
    def ask(images, prompt):
        content = [{"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(b).decode()}} for b in images]
        content.append({"type": "text", "text": prompt})
        body = dict(model=MODEL, messages=[{"role": "user", "content": content}], temperature=0, seed=0,
                    chat_template_kwargs={"enable_thinking": False}, max_tokens=max_tokens)
        if stream:
            body.update(stream=True, stream_options={"include_usage": True})
        req = urllib.request.Request(base + "/chat/completions", data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json", "Authorization": "Bearer " + key, "User-Agent": "robotable-app-server/1.0"})
        t0 = time.monotonic()
        with urllib.request.urlopen(req, timeout=3000) as r:
            if not stream:
                j = json.loads(r.read().decode())
                u = j.get("usage") or {}; text = j["choices"][0]["message"]["content"] or ""; fin = j["choices"][0].get("finish_reason"); mdl = j.get("model")
            else:
                parts, u, fin, mdl, first, last_print = [], {}, None, None, None, t0
                for line in r:
                    line = line.decode("utf-8", "replace").strip()
                    if not line.startswith("data:") or line[5:].strip() == "[DONE]":
                        continue
                    j = json.loads(line[5:].strip()); mdl = j.get("model") or mdl; u = j.get("usage") or u
                    for c in j.get("choices") or []:
                        d = (c.get("delta") or {}).get("content") or ""
                        if d and first is None:
                            first = time.monotonic() - t0
                            print(f"[진행] 첫 조각 {first:.1f}초", flush=True)
                        parts.append(d); fin = c.get("finish_reason") or fin
                    if time.monotonic() - last_print >= 60:
                        last_print = time.monotonic(); txt = "".join(parts)
                        ts = re.findall(r'"t"\s*:\s*(\d+)', txt)
                        print(f"[진행] {time.strftime('%H:%M:%S')} {last_print - t0:.0f}초, 받은 줄 {len(ts)}, 마지막 초 {ts[-1] if ts else '-'}, 글자 {len(txt)}", flush=True)
                text = "".join(parts)
        return text, dict(model=mdl, in_tokens=u.get("prompt_tokens"), out_tokens=u.get("completion_tokens"), finish=fin)
    return ask


def frames(cache, vids):
    out, seams, off = [], [], 0
    for v in vids:
        d = pathlib.Path(cache) / "one_sec" / "frames" / v
        fr = sorted(((int(p.stem), p) for p in d.glob("*.jpg")), key=lambda x: x[0])
        n = fr[-1][0] + 1
        if off:
            seams.append(off)
        out += [(off + t, p.read_bytes()) for t, p in fr]
        off += n
    return out, off, seams


def win_stats(rows, a, b):
    w = [r for r in rows if a <= app_flow._as_int(r.get("t")) < b]
    if not w:
        return dict(rows=0)
    empty = sum(1 for r in w if not str(r.get("object", "") or "").strip())
    descs = [str(r.get("desc", "") or "").strip() for r in w]
    vo = [(str(r.get("verb", "") or ""), str(r.get("object", "") or "").lower().strip()) for r in w]
    return dict(rows=len(w), object_empty_ratio=round(empty / len(w), 3), distinct_desc_ratio=round(len(set(descs)) / len(w), 3),
                distinct_verb_object_ratio=round(len(set(vo)) / len(w), 3))


def step_starts(recipe):
    s = []
    for x in recipe or []:
        if isinstance(x, dict):
            for k in ("start", "start_s", "from", "s"):
                if k in x:
                    s.append(app_flow._as_int(x[k])); break
    return s


def analyse(res, seconds, seams):
    rows = res.get("readings") or []
    ts = [app_flow._as_int(r.get("t")) for r in rows]
    got = set(ts)
    missing = [t for t in range(seconds) if t not in got]
    starts = step_starts(res.get("recipe"))
    return dict(rows=len(rows), rows_per_sec=round(len(rows) / seconds, 3), distinct_t=len(got), dup_t=len(ts) - len(got),
                missing_t=len(missing), first_missing=missing[:10], last_t=max(ts) if ts else None,
                first3=win_stats(rows, 0, 180), last3=win_stats(rows, seconds - 180, seconds),
                step_starts=starts, seams=seams,
                seam_has_boundary_5s=[any(abs(s - m) <= 5 for s in starts) for m in seams])


def run_single(ask, fr, seconds):
    return app_flow.app_flow(ask, ask, fr, seconds, 1)


def run_chunk(ask, fr, seconds):
    calls, rows, prefixes = [], [], []
    t0 = time.monotonic()
    for a in range(0, seconds, CHUNK):
        part = [(t, b) for t, b in fr if a <= t < a + CHUNK]
        if not part:
            continue
        sh = app_flow.sheets(part)
        pre = PREFIX.replace("{A}", "0").replace("{B}", str(a)).replace("{LOG}", app_flow.log_text(rows, a, 1)) if rows else ""
        prefixes.append(dict(chunk_start=a, prefix=pre))
        lab = app_flow.call(ask, f"read_{a}", sh, pre + app_flow.read_prompt([t for t, _ in part], len(sh), 1), calls)
        rows += [r for r in app_flow.rows_of(lab) if a <= app_flow._as_int(r.get("t")) < a + CHUNK]
    res = app_flow.after_read(ask, rows, len(fr), seconds, 1, calls)
    res.update(calls=calls, timing=dict(total_s=round(time.monotonic() - t0, 2)), n_frames=len(fr), seconds=seconds, every=1, prefixes=prefixes)
    return res


def compare(a, b, seconds):
    ra = {app_flow._as_int(r.get("t")): r for r in a.get("readings") or []}
    rb = {app_flow._as_int(r.get("t")): r for r in b.get("readings") or []}
    both = sorted(set(ra) & set(rb))
    same_o = sum(1 for t in both if str(ra[t].get("object", "") or "").lower().strip() == str(rb[t].get("object", "") or "").lower().strip())
    same_v = sum(1 for t in both if str(ra[t].get("verb", "") or "").strip() == str(rb[t].get("verb", "") or "").strip())
    sa, sb = step_starts(a.get("recipe")), step_starts(b.get("recipe"))
    m = sum(1 for s in sb if any(abs(s - x) <= 5 for x in sa))
    return dict(common_t=len(both), same_object_ratio=round(same_o / max(1, len(both)), 3), same_verb_ratio=round(same_v / max(1, len(both)), 3),
                steps_single=len(sa), steps_chunk=len(sb), chunk_starts_within5s_of_single=round(m / max(1, len(sb)), 3),
                single_starts_within5s_of_chunk=round(sum(1 for s in sa if any(abs(s - x) <= 5 for x in sb)) / max(1, len(sa)), 3))


def main():
    ap = argparse.ArgumentParser()
    for k in ("--base", "--key-file", "--cache", "--out"):
        ap.add_argument(k, required=True)
    ap.add_argument("--set", choices=list(SETS), required=True); ap.add_argument("--mode", choices=["single", "chunk"], required=True)
    ap.add_argument("--max-tokens", type=int, required=True); ap.add_argument("--compare"); ap.add_argument("--stream", action="store_true")
    a = ap.parse_args()
    key = pathlib.Path(a.key_file).read_text(encoding="utf-8").strip()
    fr, seconds, seams = frames(a.cache, SETS[a.set])
    ask = ask_fn(a.base.rstrip("/"), key, a.max_tokens, a.stream)
    print(a.set, a.mode, seconds, "초", len(fr), "장", time.strftime("%H:%M:%S"), flush=True)
    res = run_single(ask, fr, seconds) if a.mode == "single" else run_chunk(ask, fr, seconds)
    out = dict(set=a.set, mode=a.mode, videos=SETS[a.set], concatenated=len(SETS[a.set]) > 1, seconds=seconds, max_tokens=a.max_tokens,
               state=res.get("state"), complete=app_flow.complete(res), steps=len(res.get("recipe") or []), ko=res.get("ko"),
               total_s=res["timing"]["total_s"], sec_per_video_min=round(res["timing"]["total_s"] / (seconds / 60), 1),
               calls=[dict(stage=c["stage"], ok=c["ok"], s=c["s"], meta=c.get("meta"), err=c.get("err")) for c in res["calls"]],
               analysis=analyse(res, seconds, seams), prefixes=res.get("prefixes"), readings=res.get("readings"), recipe=res.get("recipe"),
               raw_read_tail=[(c.get("text") or "")[-600:] for c in res["calls"] if c["stage"].startswith("read")])
    if a.compare and pathlib.Path(a.compare).exists():
        out["vs_single"] = compare(json.loads(pathlib.Path(a.compare).read_text(encoding="utf-8")), res, seconds)
    pathlib.Path(a.out).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in out.items() if k not in ("readings", "recipe", "prefixes", "raw_read_tail")}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
