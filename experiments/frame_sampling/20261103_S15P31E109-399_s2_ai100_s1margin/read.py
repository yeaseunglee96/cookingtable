"""S15P31E109-399 2단계: 고른 초의 프레임을 Gemini 3.8 Flash(thinking medium)에 묶음으로 보내 상태 라벨을 받는다.

정답(labels.ai.csv)을 만든 지시문(`20261022_sources100_final_v2/run.py`의 common + recipe-stage-events-v1)을 그대로 쓰고,
바꾸는 것은 해상도(720p/480p 프레임), 호출당 프레임 수, 보낼 초 목록뿐이다. 정답 생성은 30초 core + 앞뒤 2초 context에
segment→describe→audit 3단계였지만, 여기서는 묶음마다 segment 1단계만 호출한다(토큰·맥락 비교용, README에 명시).

키: 환경변수 GEMINI_API_KEY 또는 --env 로 준 파일의 GEMINI_API_KEY. 값은 출력·저장하지 않는다.
실행: python read.py <clip12> --res 720 --batch 25 [--seconds full] [--run pilot] [--env <경로>]
산출: runs/<run>/<clip>/<res>p_b<batch>_<selection>/ {call_###.json(응답·usage), segments.json, receipt.json}
"""
import argparse
import base64
import hashlib
import json
import os
import pathlib
import sys
import time
import urllib.error
import urllib.request

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "tools/labeling_desktop"))
from policy import PROMPT_POLICY  # noqa: E402

MODEL, THINKING = "gemini-3.8-flash", "medium"
SCHEMA = json.loads((ROOT / "tools/labeling_handoff/checkpoints/20261022_sources100_final_v2/output-schema.json").read_text(encoding="utf-8"))
if "oneOf" in SCHEMA:
    SCHEMA["anyOf"] = SCHEMA.pop("oneOf")
URL = "https://generativelanguage.googleapis.com/v1beta/models/" + MODEL + ":generateContent"


def prompt(start, end, res):
    # 정답 생성 지시문과 같은 문장. 해상도 문구와 'context' 문장만 실제 입력에 맞춘다(묶음 밖 context 프레임 없음).
    return (f"You annotate visible cooking footage. This is an unreviewed AI draft. Timestamps use media-relative seconds. "
            f"Output English JSON only. Chronological 1 FPS frames, limited to {res}p, each preceded by its timestamp. "
            f"Annotate ONLY core [{start}, {end}). Full contiguous core coverage, no gaps/overlap. "
            f"Boundary precision is limited by 1 FPS; do not invent subsecond internal boundaries. Never hallucinate masked/missing events "
            f"or ingredient identities. Mark uncertainty in description. Camera cuts alone do not prove cooking-stage changes. "
            f"No minimum event duration.\n{PROMPT_POLICY}\nReturn "
            '{"segments":[{"start_s":number,"end_s":number,"label":"short cooking stage/event","description":"visible evidence; '
            'objects, tools, movement, simultaneous actions and state; uncertainty"}],"flags":["limitations"]}. '
            "Stable neutral/unknown intervals must be honestly described. Window edges are computational boundaries requiring later "
            "human review, not inferred events.\nPhase: First identify chronological cooking stages and short ingredient/condition events. "
            "Produce candidate temporal segmentation.\n")


def api_key(env_path):
    if os.environ.get("GEMINI_API_KEY"):
        return os.environ["GEMINI_API_KEY"]
    if env_path:
        lines = [l.strip().removeprefix("export ") for l in pathlib.Path(env_path).read_text(encoding="utf-8-sig").splitlines() if l.strip()]
        for line in lines:
            if line.startswith("GEMINI_API_KEY="):
                return line.split("=", 1)[1].strip().strip("\"'")
        if len(lines) == 1 and "=" not in lines[0]:  # 키 값만 한 줄 있는 파일
            return lines[0]
    raise SystemExit("GEMINI_API_KEY 가 없습니다(환경변수 또는 --env). 값은 출력하지 않습니다.")


def call(key, seconds, frames_dir, res, out):
    """seconds(오름차순)의 프레임을 한 번에 보내고 응답 원문·usage를 저장한다. 이미 저장된 호출은 다시 보내지 않는다."""
    if out.exists():
        prev = json.loads(out.read_text(encoding="utf-8"))
        if "error" not in prev:
            return prev
        out.rename(out.with_name(f"{out.stem}.failed-{int(out.stat().st_mtime)}.json"))  # 실패 기록은 지우지 않고 남긴 뒤 다시 보낸다
    start, end = seconds[0], seconds[-1] + 1
    text = prompt(start, end, res)
    parts, inputs = [{"text": text}], []
    for t in seconds:
        data = (frames_dir / f"{t:04d}.jpg").read_bytes()
        inputs.append(dict(t=t, sha256=hashlib.sha256(data).hexdigest(), bytes=len(data)))
        parts += [{"text": f"t={t}s"}, {"inlineData": {"mimeType": "image/jpeg", "data": base64.b64encode(data).decode()}}]
    payload = {"contents": [{"role": "user", "parts": parts}],
               "generationConfig": {"responseMimeType": "application/json", "responseJsonSchema": SCHEMA,
                                    "thinkingConfig": {"thinkingLevel": THINKING}}}
    t0 = time.time()
    req = urllib.request.Request(URL, data=json.dumps(payload).encode(), method="POST",
                                 headers={"x-goog-api-key": key, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=600) as r:
            status, raw = r.status, r.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        status, raw = e.code, e.read().decode("utf-8", "replace")
    rec = dict(core=[start, end], seconds=seconds, inputs=inputs, prompt_sha256=hashlib.sha256(text.encode()).hexdigest(),
               http_status=status, latency_s=round(time.time() - t0, 2), requested_model=MODEL, thinking=THINKING)
    try:
        body = json.loads(raw)
    except ValueError:
        body = {"text": raw[:2000]}
    rec["actual_model"] = body.get("modelVersion")
    rec["usage"] = body.get("usageMetadata")
    try:
        rec["parsed"] = json.loads(body["candidates"][0]["content"]["parts"][-1]["text"])
    except Exception as e:  # 실패도 보존한다
        rec["error"] = f"{type(e).__name__}: {str(body)[:500]}"
    out.write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
    return rec


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("clip")
    ap.add_argument("--res", type=int, choices=(720, 480), required=True)
    ap.add_argument("--batch", type=int, required=True)
    ap.add_argument("--seconds", default="full", help="full 또는 초 목록 JSON 파일")
    ap.add_argument("--run", default="pilot")
    ap.add_argument("--env", default=None)
    a = ap.parse_args()
    frames_dir = HERE / "cache" / a.clip / f"{a.res}p" / "frames"
    n = len(list(frames_dir.glob("*.jpg")))
    seconds = list(range(n)) if a.seconds == "full" else sorted(json.loads(pathlib.Path(a.seconds).read_text()))
    sel = "full" if a.seconds == "full" else pathlib.Path(a.seconds).stem
    out = HERE / "runs" / a.run / a.clip / f"{a.res}p_b{a.batch}_{sel}"
    out.mkdir(parents=True, exist_ok=True)
    key = api_key(a.env)
    calls = [call(key, seconds[i:i + a.batch], frames_dir, a.res, out / f"call_{i // a.batch:03d}.json")
             for i in range(0, len(seconds), a.batch)]
    segs = [s for c in calls for s in (c.get("parsed") or {}).get("segments", [])]
    usage = {k: sum((c.get("usage") or {}).get(k, 0) or 0 for c in calls)
             for k in ("promptTokenCount", "candidatesTokenCount", "thoughtsTokenCount", "totalTokenCount")}
    (out / "segments.json").write_text(json.dumps(segs, ensure_ascii=False, indent=1), encoding="utf-8")
    receipt = dict(clip=a.clip, res=a.res, batch=a.batch, selection=sel, frames=len(seconds), calls=len(calls),
                   failed=sum("error" in c for c in calls), actual_models=sorted({str(c.get("actual_model")) for c in calls}),
                   usage=usage, latency_s=round(sum(c.get("latency_s", 0) for c in calls), 1))
    (out / "receipt.json").write_text(json.dumps(receipt, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(receipt, ensure_ascii=False))


if __name__ == "__main__":
    main()
