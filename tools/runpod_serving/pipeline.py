"""영상 한 편의 사진 묶음 → 구간별 재료, 사진별 (동작, 대상), 영상별 재료 목록.

Runpod 포드 안에서 `server.py`가 부른다. 모델은 같은 포드에 뜬 vLLM 서버 둘(OpenAI 호환)이다.
  - 재료 모델(`ingr`): 기본 2B + 마디 1-다-1 가지 A 어댑터를 합친 모델. 목록 만들기와 고르기(마디 1-다-3 가지 (가), 채택)
  - 동작 모델(`action`): 기본 2B(FP8) + 어댑터 t4ep4. 3초 사진 8장 창마다 (동작, 대상)(S15P31E109-499의 서빙 후보, 채택 아님)
어떤 모델·지시문·사진 크기를 쓰는지는 모두 `latest.json`에서 읽는다. 여기에는 값을 박아 두지 않는다.

입력(JSON):
  {"video_id": "...", "every": 3,
   "frames": [{"t": 0, "jpeg_b64": "..."}, ...],           # 시각(초)이 붙은 JPEG. 앱이 올리는 것과 같은 형태
   "segments": [{"a": 0, "b": 3, "t": 1}, ...],             # 선택. 없으면 사진 한 장 = 구간 하나
   "stages": ["ingredients", "action"]}                     # 선택. 기본은 latest.json에서 켜진 단계 전부
출력: README.md 4절.
"""
import base64, concurrent.futures as cf, hashlib, io, json, pathlib, re, time, urllib.request

HERE = pathlib.Path(__file__).resolve().parent
VIS = {"observed", "uncertain", "not_visible"}


class BadRequest(ValueError):
    pass


def load_latest(path):
    L = json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
    prompts = {}
    for st in ("ingredient_list", "ingredient_pick", "action_read"):
        p = L["stages"][st].get("prompt")
        if not p:
            continue
        raw = (HERE / p["file"]).read_bytes()
        got = hashlib.sha256(raw).hexdigest()
        if got != p["sha256"]:
            raise RuntimeError(f"지시문 해시가 latest.json과 다르다: {p['file']} {got}")
        prompts[st] = raw.decode("utf-8")
    return L, prompts


def _post(url, body, timeout):
    req = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def chat(port, model, images, text, max_tokens, timeout=120):
    """images: [(mime, bytes)]. temperature 0, 생각 끔(실험의 SamplingParams와 같게)."""
    content = [{"type": "image_url", "image_url": {"url": f"data:{m};base64,{base64.b64encode(b).decode()}"}} for m, b in images]
    content.append({"type": "text", "text": text})
    body = dict(model=model, messages=[{"role": "user", "content": content}], temperature=0, max_tokens=max_tokens, seed=0,
                chat_template_kwargs={"enable_thinking": False})
    t0 = time.monotonic()
    r = _post(f"http://127.0.0.1:{port}/v1/chat/completions", body, timeout)
    u = r.get("usage") or {}
    return r["choices"][0]["message"]["content"] or "", dict(in_tokens=u.get("prompt_tokens"), out_tokens=u.get("completion_tokens"), ms=round((time.monotonic() - t0) * 1000))


def _resize_long(im, w):
    """실험 prep.py frames()와 같은 줄이기: 긴 변을 w로, 짝수 크기, LANCZOS. 원본이 더 작으면 그대로."""
    from PIL import Image
    r = min(1.0, w / max(im.size))
    if r == 1.0:
        return im
    return im.resize((round(im.width * r / 2) * 2, round(im.height * r / 2) * 2), Image.LANCZOS)


def _resize_width(im, w):
    """435 vlm_read.frame()과 같은 줄이기: 가로를 w로, 높이는 비율·짝수, LANCZOS."""
    from PIL import Image
    return im.resize((w, round(im.height * w / im.width / 2) * 2), Image.LANCZOS)


def _png(im):
    b = io.BytesIO(); im.save(b, format="PNG")   # 줄인 사진은 손실 없이 넘긴다(다시 JPEG로 압축하지 않음)
    return ("image/png", b.getvalue())


def parse_list(text):
    """524 read_vllm.py parse_list()와 같다."""
    o = []
    try:
        d = json.JSONDecoder().raw_decode(text[text.index("{"):])[0]
        for k in ("ingredients", "tools"):
            for x in d.get(k) or []:
                x = str(x).strip().lower()
                if x and x not in o:
                    o.append(x)
    except Exception:
        pass
    return o


def parse_field(text, field):
    """564 common.py parse_field()와 같은 뜻: 응답의 첫 JSON 객체에서 한 칸. 못 꺼내면 빈 문자열."""
    if not text:
        return ""
    for m in re.finditer(r"\{[^{}]*\}", text, re.S):
        try:
            v = json.loads(m.group(0)).get(field)
            if isinstance(v, str):
                return v.strip().lower()
        except Exception:
            continue
    return ""


def first_json(text):
    """435 vlm_read.first_json()과 같다."""
    m = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    body = (m.group(1) if m else text).strip()
    for pat in (r"\{.*\}", r"\[.*\]"):
        if body.startswith(pat[1]) or not m:
            mm = re.search(pat, body, re.S)
            if mm:
                try:
                    v = json.loads(mm.group(0))
                except json.JSONDecodeError:
                    continue
                return {"frames": v} if isinstance(v, list) else v
    return None


def parse_action(text, n):
    """창 하나의 답 → 사진 n장의 행. id가 1..n이 아니면 0..n-1을 1씩 미는 규칙(435 parse_id)까지만 받는다."""
    try:
        v = first_json(text)
    except Exception:
        v = None
    fr = v.get("frames") if isinstance(v, dict) else None
    if not isinstance(fr, list) or len(fr) != n or not all(isinstance(r, dict) for r in fr):
        return None
    ids = [r.get("id") for r in fr]
    if not all(isinstance(i, int) for i in ids):
        return None
    if sorted(ids) == list(range(n)):
        fr = [dict(r, id=r["id"] + 1) for r in fr]
    elif sorted(ids) != list(range(1, n + 1)):
        return None
    if not all(r.get("visibility") in VIS for r in fr):
        return None
    return {r["id"]: r for r in fr}


def _fmt_t(t):
    return str(int(t)) if float(t).is_integer() else f"{t:g}"


def process(req, L, prompts):
    from PIL import Image
    T = {}
    t_all = time.monotonic()
    frames = req.get("frames") or []
    if not frames:
        raise BadRequest("frames가 비었다")
    if len(frames) > L["limits"]["max_frames"]:
        raise BadRequest(f"사진은 최대 {L['limits']['max_frames']}장")
    every = req.get("every", 3)
    fr = []
    for f in frames:
        try:
            raw = base64.b64decode(f["jpeg_b64"])
            im = Image.open(io.BytesIO(raw)); im.load(); im = im.convert("RGB")
        except Exception as e:
            raise BadRequest(f"사진을 읽지 못했다(t={f.get('t')}): {e}")
        fr.append(dict(t=float(f["t"]), raw=raw, im=im))
    fr.sort(key=lambda x: x["t"])
    by_t = {x["t"]: x for x in fr}
    if req.get("segments"):
        segs = [dict(a=float(s["a"]), b=float(s["b"]), t=float(s["t"])) for s in req["segments"]]
        for s in segs:
            if s["t"] not in by_t:
                raise BadRequest(f"구간 대표 시각 {s['t']}의 사진이 frames에 없다")
        seg_src = "caller"
    else:
        segs = [dict(a=x["t"], b=(fr[i + 1]["t"] if i + 1 < len(fr) else x["t"] + every), t=x["t"]) for i, x in enumerate(fr)]
        seg_src = "per_frame"
    stages = req.get("stages") or [k for k in ("ingredients", "action") if L["stages"][{"ingredients": "ingredient_pick", "action": "action_read"}[k]].get("enabled")]
    T["decode_ms"] = round((time.monotonic() - t_all) * 1000)
    # 단계별 상태(adopted/provisional/candidate/none). 앱이 이 값을 보고 결과를 쓸지 고른다
    status = {"ingredients": L["stages"]["ingredient_pick"].get("status_code"), "action": L["stages"]["action_read"].get("status_code"),
              "segmentation": L["stages"]["segmentation"].get("status_code") if seg_src == "per_frame" else "caller"}
    out = dict(version=L["version"], stage_status=status, video_id=req.get("video_id"), segmentation=seg_src, n_frames=len(fr), n_segments=len(segs),
               ingredients=None, segments=[dict(s) for s in segs], frames=[dict(t=x["t"]) for x in fr], usage={}, errors=[])
    pool = cf.ThreadPoolExecutor(max_workers=L["limits"]["parallel_requests"])
    jobs = {}

    if "action" in stages:
        A = L["stages"]["action_read"]
        wins = [fr[i:i + A["window"]] for i in range(0, len(fr), A["window"])]
        def read_win(w):
            lay = "\n".join(f"Image {i + 1}: second {_fmt_t(x['t'])}" for i, x in enumerate(w))
            text = prompts["action_read"].replace("{LAYOUT}", lay).replace("{EVERY}", _fmt_t(every))
            imgs = [_png(_resize_width(x["im"], A["image_width"])) for x in w]
            res = []
            for _ in range(1 + A["retries"]):
                txt, u = chat(A["port"], A["served_name"], imgs, text, A["max_tokens"])
                res.append(u)
                rows = parse_action(txt, len(w))
                if rows is not None:
                    return rows, txt, res
            return None, txt, res
        t0 = time.monotonic()
        jobs["action"] = (t0, [pool.submit(read_win, w) for w in wins], wins)

    if "ingredients" in stages:
        LS, PS = L["stages"]["ingredient_list"], L["stages"]["ingredient_pick"]
        t0 = time.monotonic()
        if len(segs) <= LS["max_images"]:
            lt = [s["t"] for s in segs]          # 실험과 같다: 목록 사진 = 구간 대표 사진
        else:
            k = LS["max_images"]; lt = [fr[round(i * (len(fr) - 1) / (k - 1))]["t"] for i in range(k)]
        limgs = [_png(_resize_long(by_t[t]["im"], LS["image_long_side"])) for t in lt]
        txt, u = chat(LS["port"], LS["served_name"], limgs, prompts["ingredient_list"].format(n=len(limgs)), LS["max_tokens"])
        items = parse_list(txt)
        T["ingredient_list_ms"] = round((time.monotonic() - t0) * 1000)
        out["ingredients"] = items
        out["ingredient_list_raw"] = txt
        out["ingredient_list_times"] = lt
        out["usage"]["ingredient_list"] = dict(calls=1, in_tokens=u["in_tokens"], out_tokens=u["out_tokens"])
        if not items:
            out["errors"].append("재료 목록이 비었다(목록 답을 해석하지 못함). 고르기는 빈 목록으로 돈다")
        ptext = prompts["ingredient_pick"].format(items=", ".join(items))
        t1 = time.monotonic()
        def pick(s):
            x = by_t[s["t"]]
            img = ("image/jpeg", x["raw"]) if PS["image"] == "unresized" else _png(_resize_long(x["im"], int(PS["image"])))
            return chat(PS["port"], PS["served_name"], [img], ptext, PS["max_tokens"])
        futs = [pool.submit(pick, s) for s in segs]
        pu = dict(calls=len(segs), in_tokens=0, out_tokens=0)
        for s, f in zip(out["segments"], futs):
            txt, u = f.result()
            s["ingredient"] = parse_field(txt, "object")
            s["ingredient_raw"] = txt
            pu["in_tokens"] += u["in_tokens"] or 0; pu["out_tokens"] += u["out_tokens"] or 0
        T["ingredient_pick_ms"] = round((time.monotonic() - t1) * 1000)
        out["usage"]["ingredient_pick"] = pu

    if "action" in jobs:
        t0, futs, wins = jobs["action"]
        au = dict(calls=0, windows=len(wins), failed_windows=0, in_tokens=0, out_tokens=0)
        k = 0
        for w, f in zip(wins, futs):
            rows, txt, us = f.result()
            au["calls"] += len(us)
            for u in us:
                au["in_tokens"] += u["in_tokens"] or 0; au["out_tokens"] += u["out_tokens"] or 0
            if rows is None:
                au["failed_windows"] += 1
            for i, x in enumerate(w):
                r = (rows or {}).get(i + 1)
                o = out["frames"][k]; k += 1
                if r:
                    o.update(verb=str(r.get("verb", "")), object=str(r.get("object", "")), state=str(r.get("state", "")), visibility=r.get("visibility"))
                else:
                    o.update(verb=None, object=None, state=None, visibility=None, read_failed=True)
        T["action_read_ms"] = round((time.monotonic() - t0) * 1000)
        out["usage"]["action_read"] = au
    pool.shutdown(wait=False)

    # 초별 표: 사진 시각마다 (동작, 동작 판독의 대상, 그 시각이 든 구간의 재료)
    tl = []
    for o in out["frames"]:
        seg = next((s for s in out["segments"] if s["a"] <= o["t"] < s["b"]), None)
        tl.append(dict(t=o["t"], verb=o.get("verb"), object=o.get("object"), ingredient=(seg or {}).get("ingredient")))
    out["timeline"] = tl
    T["total_ms"] = round((time.monotonic() - t_all) * 1000)
    out["timing_ms"] = T
    out["build"] = dict(version=L["version"], created_at=L["created_at"],
                        stages={k: {kk: v.get(kk) for kk in ("status_code", "status", "served_name", "model", "adapter", "prompt", "image", "image_long_side", "image_width", "quantization") if kk in v}
                                for k, v in L["stages"].items()})
    return out
