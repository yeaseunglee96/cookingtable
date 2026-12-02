"""마디 4-23(S15P31E109-745) 프록시 100초 시험(조율 세션 15:10 지시).
Runpod HTTPS 프록시(https://<포드 ID>-8000.proxy.runpod.net/v1)가 100초 넘게 걸리는 판독 요청을
  (가) "stream": true 일 때 끊지 않는지, (나) 스트리밍이 아닐 때 실제로 100초에서 끊는지 본다.
입력: smoke.py --one-sec가 미리 뽑아 둔 1초 간격 사진 107장(sha256-dccab305e722)을 4번 되풀이해 시각 0~427초, 묶음 36장으로 만든다
(긴 영상이 없어서 같은 사진을 되풀이한 것이다. 답 내용은 보지 않고 연결이 끝까지 가는지와 시간만 본다).
두 요청은 동시에 보낸다(시험 시간을 줄이려고). 그래서 각 요청의 걸린 시간은 혼자 보낼 때보다 길 수 있다.

python stream_test.py --proxy <프록시 .../v1> --key-file <키 파일> --cache <smoke_cache> --out <결과 json> [--repeat 4]
"""
import argparse, base64, json, pathlib, sys, threading, time, urllib.error, urllib.request

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "20261112_S15P31E109-701_apifree_pipeline" / "pod"))
import app_flow  # noqa: E402

MODEL = "q27-745"
# 첫 시도(15:29)에 파이썬 기본 머리말(Python-urllib/3.x)은 프록시 앞단(Cloudflare)이 403 "error code: 1010"으로 막았다. --ua로 바꿔 본다.
UA = "Python-urllib"


def body(sheets, prompt, stream):
    content = [{"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(b).decode()}} for b in sheets]
    content.append({"type": "text", "text": prompt})
    b = dict(model=MODEL, messages=[{"role": "user", "content": content}], temperature=0, seed=0,
             chat_template_kwargs={"enable_thinking": False}, max_tokens=32000)
    if stream:
        b["stream"] = True; b["stream_options"] = {"include_usage": True}
    return json.dumps(b).encode()


def run(url, key, data, stream, out):
    t0 = time.monotonic(); r = dict(stream=stream)
    req = urllib.request.Request(url + "/chat/completions", data=data, headers={"Content-Type": "application/json", "Authorization": "Bearer " + key, "User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=1200) as resp:
            r["http"] = resp.status
            if stream:
                n, first, finish, usage, chars = 0, None, None, None, 0
                for line in resp:
                    line = line.decode("utf-8", "replace").strip()
                    if not line.startswith("data:"):
                        continue
                    d = line[5:].strip()
                    if d == "[DONE]":
                        r["done_marker"] = True; break
                    j = json.loads(d); n += 1
                    if first is None:
                        first = time.monotonic() - t0
                    for c in j.get("choices") or []:
                        chars += len((c.get("delta") or {}).get("content") or "")
                        finish = c.get("finish_reason") or finish
                    usage = j.get("usage") or usage
                r.update(chunks=n, first_chunk_s=round(first or 0, 1), finish=finish, usage=usage, chars=chars)
            else:
                j = json.loads(resp.read().decode())
                r.update(finish=j["choices"][0].get("finish_reason"), usage=j.get("usage"), chars=len(j["choices"][0]["message"]["content"] or ""))
    except urllib.error.HTTPError as e:
        r.update(http=e.code, err=e.read().decode("utf-8", "replace")[:300])
    except Exception as e:
        r.update(err=f"{type(e).__name__}: {e}"[:300])
    r["s"] = round(time.monotonic() - t0, 1); out.append(r)
    print(json.dumps(r, ensure_ascii=False), flush=True)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--proxy", required=True); ap.add_argument("--key-file", required=True)
    ap.add_argument("--cache", required=True); ap.add_argument("--out", required=True); ap.add_argument("--repeat", type=int, default=4)
    ap.add_argument("--video", default="sha256-dccab305e722")
    ap.add_argument("--ua", default="robotable-app-server/1.0")
    a = ap.parse_args()
    global UA; UA = a.ua
    key = pathlib.Path(a.key_file).read_text(encoding="utf-8").strip(); url = a.proxy.rstrip("/")
    d = pathlib.Path(a.cache) / "one_sec" / "frames" / a.video
    src = sorted(((int(p.stem), p.read_bytes()) for p in d.glob("*.jpg")), key=lambda x: x[0])
    fr = [(i, b) for i, (_, b) in enumerate([x for _ in range(a.repeat) for x in src])]
    sh = app_flow.sheets(fr); prompt = app_flow.read_prompt([t for t, _ in fr], len(sh), 1)
    res = dict(proxy=url, n_frames=len(fr), n_sheets=len(sh), note="같은 107장을 되풀이, 두 요청 동시 전송", runs=[])
    print(len(fr), "장", len(sh), "묶음", flush=True)
    th = [threading.Thread(target=run, args=(url, key, body(sh, prompt, s), s, res["runs"])) for s in (True, False)]
    for t in th:
        t.start()
    for t in th:
        t.join()
    pathlib.Path(a.out).write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
