"""마디 6-1: 클립의 묶음 사진(12장, 4열 x 3행) 1장을 Claude Sonnet에 주고 꼬리표 JSON을 받는다.

호출: 구독 로그인 `claude -p --model claude-sonnet-5-5 --effort medium`(마디 4-7 run_c.py의 sonnet()과 같은 방법).
유료 API 키를 쓰지 않도록 자식 프로세스 환경에서 ANTHROPIC_API_KEY·ANTHROPIC_AUTH_TOKEN을 지운다. 도구는 끈다.
클립당 1회. 답이 JSON 규칙에 맞지 않거나 호출이 실패하면 같은 클립을 1회만 다시 부른다(재시도). 전체 호출 상한은 PREREG.md 4절.
<결과 폴더>/STOP 파일이 있으면 새 호출을 시작하지 않는다(Claude 5시간 한도 85% 대비).
python classify.py <clips.json> <사진 폴더> <결과 폴더> [--only <clip,...>] [--workers 4] [--max-calls N]
"""
import argparse, base64, concurrent.futures as cf, json, os, pathlib, subprocess, threading, time

ENV = {k: v for k, v in os.environ.items() if k not in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")}
MODEL = "claude-sonnet-5-5"

# 축마다 값 목록을 미리 닫는다(PREREG.md 3절과 같음). "other"는 "기타".
AXES = {
    "cuisine": ("one", ["korean", "chinese", "japanese", "western", "baking_dessert", "southeast_asian", "south_asian", "other", "unknown"]),
    "viewpoint": ("one", ["fixed_front", "fixed_overhead", "fixed_side", "first_person", "handheld", "mixed"]),
    "actions": ("many", ["cut", "peel_trim", "mix_stir", "stir_fry", "boil_simmer", "deep_fry", "bake_roast_grill", "knead_shape",
                         "pour_add", "season", "wash", "plate_serve", "other"]),
    "ingredients": ("many", ["vegetable", "meat", "seafood", "egg", "noodle_pasta", "rice_grain", "flour_dough", "dairy", "tofu_bean",
                             "fruit", "sauce_liquid", "other"]),
    "tools": ("many", ["knife_board", "pan_wok", "pot", "oven", "bowl_whisk", "spatula_ladle", "electric_appliance", "grill", "hands_only", "other"]),
    "hands_visible": ("one", ["none", "low", "medium", "high"]),
    "occlusion": ("one", ["low", "medium", "high"]),
    "overlay_text": ("one", ["none", "some", "heavy"]),
    "edit_cuts": ("one", ["few", "many"]),
    "brightness": ("one", ["bright", "normal", "dark"]),
    "setting": ("one", ["home_kitchen", "commercial_kitchen", "class_studio", "outdoor", "other"]),
}

PROMPT = """This image is a contact sheet of 12 frames sampled evenly from one cooking video clip (left to right, top to bottom; the yellow number is the time in seconds).
Describe the clip with the fixed tag set below so we can measure how diverse our robot-learning training videos are.
Look only at what is visible. Use exactly the listed values. Reply with ONE JSON object and nothing else.

{
 "cuisine": one of [korean, chinese, japanese, western, baking_dessert, southeast_asian, south_asian, other, unknown],
 "viewpoint": main camera viewpoint, one of [fixed_front (tripod, facing the counter/cook at roughly eye level or angled down), fixed_overhead (tripod, looking straight down), fixed_side (tripod, from the side of the counter), first_person (head/chest-mounted, cook's own view), handheld (camera moves by hand), mixed (no single viewpoint covers most frames)],
 "actions": list of cooking actions visible in at least one frame, from [cut, peel_trim, mix_stir, stir_fry, boil_simmer, deep_fry, bake_roast_grill, knead_shape, pour_add, season, wash, plate_serve, other],
 "ingredients": list of main ingredient groups visible, from [vegetable, meat, seafood, egg, noodle_pasta, rice_grain, flour_dough, dairy, tofu_bean, fruit, sauce_liquid, other],
 "tools": list of tools/cookware visible, from [knife_board, pan_wok, pot, oven, bowl_whisk, spatula_ladle, electric_appliance, grill, hands_only, other],
 "hands_visible": share of the 12 frames where a person's hand is visible: none (0), low (1-4), medium (5-8), high (9-12),
 "idle_frames": integer 0-12, number of frames where NO hand is performing a cooking action (e.g. talking person, title card, finished dish, empty counter, black frame),
 "occlusion": how much the hands/food are hidden by the person's body, arms or objects: low, medium, high,
 "overlay_text": on-screen captions/logos: none, some (small or occasional), heavy (large or most frames),
 "edit_cuts": few (mostly one continuous shot) or many (frequent scene/shot changes between frames),
 "brightness": bright, normal or dark,
 "setting": home_kitchen, commercial_kitchen (restaurant/professional), class_studio (cooking school, studio set), outdoor, other,
 "dish": short English guess of the dish or task (free text, max 8 words)
}"""


def call(img: bytes):
    content = [{"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": base64.b64encode(img).decode()}},
               {"type": "text", "text": PROMPT}]
    msg = {"type": "user", "message": {"role": "user", "content": content}}
    r = subprocess.run(["claude", "-p", "--model", MODEL, "--effort", "medium", "--input-format", "stream-json", "--output-format", "stream-json",
                        "--verbose", "--tools", "", "--setting-sources", "", "--no-session-persistence"],
                       input=json.dumps(msg) + "\n", text=True, encoding="utf-8", errors="replace", capture_output=True, env=ENV, shell=True, timeout=600)
    res = None
    for line in (r.stdout or "").splitlines():
        try:
            e = json.loads(line)
        except json.JSONDecodeError:
            continue
        if e.get("type") == "result":
            res = e
    if not res or res.get("is_error"):
        raise RuntimeError("claude -p 실패: " + (json.dumps(res)[:300] if res else (r.stderr or "")[-300:]))
    u = res.get("usage", {})
    return res.get("result") or "", dict(model=list((res.get("modelUsage") or {}).keys()), cost_usd_list=res.get("total_cost_usd"),
                                         in_tokens=u.get("input_tokens", 0) + u.get("cache_creation_input_tokens", 0) + u.get("cache_read_input_tokens", 0),
                                         out_tokens=u.get("output_tokens"), api_ms=res.get("duration_api_ms"))


def parse(text):
    s = text.strip()
    if "```" in s:
        s = s.split("```")[1]; s = s[4:] if s.startswith("json") else s
    a, b = s.find("{"), s.rfind("}")
    d = json.loads(s[a:b + 1])
    out = {}
    for k, (kind, vals) in AXES.items():
        v = d.get(k)
        if kind == "one":
            if v not in vals:
                raise ValueError(f"{k}={v!r}")
            out[k] = v
        else:
            if not isinstance(v, list):
                raise ValueError(f"{k} 목록 아님")
            bad = [x for x in v if x not in vals]
            if bad:
                raise ValueError(f"{k} 값 밖 {bad}")
            out[k] = sorted(set(v))
    it = d.get("idle_frames")
    if not isinstance(it, int) or not 0 <= it <= 12:
        raise ValueError(f"idle_frames={it!r}")
    out["idle_frames"] = it
    out["dish"] = str(d.get("dish", ""))[:80]
    return out


LOCK = threading.Lock()


def one(c, sheets, out, budget):
    p = out / f"{c['clip']}.json"
    if p.exists() or (out / f"{c['clip']}.fail.json").exists():
        return
    img = (sheets / f"{c['clip']}.jpg").read_bytes()
    tries = []
    for attempt in range(2):
        if (out / "STOP").exists():
            return
        with LOCK:
            if budget["left"] <= 0:
                return
            budget["left"] -= 1
        t0 = time.time()
        try:
            text, meta = call(img)
            tags = parse(text)
            rec = dict(clip=c["clip"], bundle=c["bundle"], tags=tags, raw=text, meta=meta, attempt=attempt + 1, tries=tries,
                       requested_model=MODEL, effort="medium", seconds=round(time.time() - t0, 1), at=time.strftime("%Y-%m-%dT%H:%M:%S"))
            p.write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
            print(c["clip"], "ok", attempt + 1, meta.get("model"), flush=True)
            return
        except Exception as e:
            tries.append(dict(error=str(e)[:300], seconds=round(time.time() - t0, 1)))
    (out / f"{c['clip']}.fail.json").write_text(json.dumps(dict(clip=c["clip"], tries=tries), ensure_ascii=False, indent=1), encoding="utf-8")
    print(c["clip"], "fail", flush=True)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("clips"); ap.add_argument("sheets"); ap.add_argument("out")
    ap.add_argument("--only"); ap.add_argument("--workers", type=int, default=4); ap.add_argument("--max-calls", type=int, required=True)
    a = ap.parse_args()
    sheets, out = pathlib.Path(a.sheets), pathlib.Path(a.out); out.mkdir(parents=True, exist_ok=True)
    clips = [c for c in json.loads(pathlib.Path(a.clips).read_text(encoding="utf-8"))["clips"] if c["status"] == "분류 대상"]
    if a.only:
        keep = a.only.split(","); clips = [c for c in clips if c["clip"] in keep]
    clips = [c for c in clips if (sheets / f"{c['clip']}.jpg").exists()]
    budget = {"left": a.max_calls}
    with cf.ThreadPoolExecutor(a.workers) as ex:
        list(ex.map(lambda c: one(c, sheets, out, budget), clips))
    print("남은 호출", budget["left"])


if __name__ == "__main__":
    main()
