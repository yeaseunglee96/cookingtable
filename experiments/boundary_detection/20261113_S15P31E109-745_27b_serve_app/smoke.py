"""마디 4-23(S15P31E109-745) 연기 시험: 서빙 포드가 앱과 같은 요청에 앱이 읽을 수 있는 답을 주는지 본다. 유료 API는 부르지 않는다.
(1) GET /models  (2) 앱과 같은 묶음 사진 1장(사진 12장, 가로 448 칸 4x3)으로 판독 호출 1회  (3) --full이면 한 편 전체를 앱 흐름(판독→묶기→한국어)으로.
(4) --one-sec이면 영상 한 편(기본 sha256-dccab305e722, 107초)을 1초마다 사진으로 뽑아(4-7 prep_frames.py와 같은 방식, 간격만 1초) 앱 흐름 세 호출.
    같은 영상의 3초 간격 기록(731 out_b/seq: 사진 36장, 묶음 3장, 판독 30.1초, 전체 35.7초, 판독 줄 36, 단계 5)과 나란히 남긴다.
    목적: 로봇의 상태와 행동을 인지시키기 위한 초 단위 (동작, 재료) 라벨 수집에 1초 간격이 붙는지 본다(조율 세션 10:45 지시).
묶음 사진·지시문·요청 본문은 4-7 pod/app_flow.py·run_pod.py(앱 StepReader.java를 옮긴 것)를 그대로 불러 쓴다.
입력 사진: 볼륨 s15p31e109-701-apifree/data.tar에서 영상 하나의 사진만 꺼낸다(--cache 폴더에 둔다, Git 밖).

python smoke.py --base <주소 .../v1> --key-file <키 파일> --cache <임시 폴더> --out <결과 json> [--full] [--one-sec [--video sha256-…]]
"""
import argparse, base64, io, json, pathlib, sys, tarfile, time, urllib.request, winreg

HERE = pathlib.Path(__file__).resolve().parent
A701 = HERE.parent / "20261112_S15P31E109-701_apifree_pipeline" / "pod"
sys.path.insert(0, str(A701))
import app_flow  # noqa: E402

MODEL = "q27-745"


def post(url, body, key, timeout=600):
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={"Content-Type": "application/json", "Authorization": "Bearer " + key})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode())


def ask_fn(base, key):
    def ask(images, prompt):   # run_pod.py chat_fn과 같은 본문
        content = [{"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(b).decode()}} for b in images]
        content.append({"type": "text", "text": prompt})
        body = dict(model=MODEL, messages=[{"role": "user", "content": content}], temperature=0, seed=0,
                    chat_template_kwargs={"enable_thinking": False}, max_tokens=16000)
        r = post(base + "/chat/completions", body, key)
        u = r.get("usage") or {}
        return r["choices"][0]["message"]["content"] or "", dict(model=r.get("model"), in_tokens=u.get("prompt_tokens"), out_tokens=u.get("completion_tokens"),
                                                                 finish=r["choices"][0].get("finish_reason"))
    return ask


def frames(cache):
    cache = pathlib.Path(cache); cache.mkdir(parents=True, exist_ok=True)
    mf = cache / "manifest.json"
    if not mf.exists() or not any(cache.glob("frames/*/*.jpg")):
        import boto3
        E = lambda n: winreg.QueryValueEx(winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment"), n)[0]
        c = boto3.client("s3", endpoint_url="https://s3api-eu-ro-1.runpod.io/", region_name="EU-RO-1",
                         aws_access_key_id=E("RUNPOD_S3_ACCESS_KEY"), aws_secret_access_key=E("RUNPOD_S3_SECRET_KEY"))
        body = c.get_object(Bucket="f1fzlowvs2", Key="s15p31e109-701-apifree/data.tar")["Body"]
        want = None
        with tarfile.open(fileobj=body, mode="r|") as tf:
            for m in tf:
                n = m.name.lstrip("./")
                if n == "manifest.json":
                    mf.write_bytes(tf.extractfile(m).read()); continue
                if n.startswith("frames/") and n.endswith(".jpg") and m.isfile():
                    v = n.split("/")[1]
                    if want is None:
                        want = v
                    if v == want:
                        p = cache / n; p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(tf.extractfile(m).read())
                    elif mf.exists():
                        break
    man = json.loads(mf.read_text(encoding="utf-8"))["videos"]
    v = next(p.name for p in (cache / "frames").iterdir() if p.is_dir())
    m = man[v]
    fr = [(t, (cache / "frames" / v / f"{t}.jpg").read_bytes()) for t in m["times"] if (cache / "frames" / v / f"{t}.jpg").exists()]
    return v, m, fr


REF3 = {"sha256-dccab305e722": dict(every=3, n_frames=36, n_sheets=3, read_s=30.1, total_s=35.7, rows=36, steps=5,
                                   src="20261113_S15P31E109-731_27b_grouping/runs/20261113_run1/out/out_b/seq/sha256-dccab305e722.json")}


def frames_1s(cache, vid):
    """볼륨 s15p31e109-697-holdout/videos/<vid>.mp4를 받아 prep_frames.one()으로 0,1,2,… < n초마다 한 장(긴 변 1280, JPEG 품질 15)."""
    import boto3, imageio_ffmpeg
    import prep_frames
    d = pathlib.Path(cache) / "one_sec"; d.mkdir(parents=True, exist_ok=True)
    mp4 = d / f"{vid}.mp4"
    if not mp4.exists():
        E = lambda n: winreg.QueryValueEx(winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment"), n)[0]
        c = boto3.client("s3", endpoint_url="https://s3api-eu-ro-1.runpod.io/", region_name="EU-RO-1",
                         aws_access_key_id=E("RUNPOD_S3_ACCESS_KEY"), aws_secret_access_key=E("RUNPOD_S3_SECRET_KEY"))
        c.download_file("f1fzlowvs2", f"s15p31e109-697-holdout/videos/{vid}.mp4", str(mp4))
    n = int(imageio_ffmpeg.count_frames_and_secs(str(mp4))[1])
    times = list(range(0, n, 1))
    for t in times:
        f = d / "frames" / vid / f"{t}.jpg"
        if not f.exists():
            prep_frames.one((mp4, t, f))
    return n, [(t, (d / "frames" / vid / f"{t}.jpg").read_bytes()) for t in times]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True); ap.add_argument("--key-file", required=True); ap.add_argument("--cache", required=True)
    ap.add_argument("--out", required=True); ap.add_argument("--full", action="store_true")
    ap.add_argument("--one-sec", action="store_true"); ap.add_argument("--video", default="sha256-dccab305e722"); ap.add_argument("--prep-only", action="store_true")
    a = ap.parse_args()
    if a.prep_only:   # 포드 없이 1초 사진만 미리 뽑아 둔다
        n, fr = frames_1s(a.cache, a.video); print(a.video, n, "초", len(fr), "장", len(app_flow.sheets(fr)), "묶음"); return
    key = pathlib.Path(a.key_file).read_text(encoding="utf-8").strip(); base = a.base.rstrip("/")
    res = dict(base=base, model=MODEL)
    t0 = time.monotonic()
    req = urllib.request.Request(base + "/models", headers={"Authorization": "Bearer " + key})
    with urllib.request.urlopen(req, timeout=60) as r:
        res["models"] = [x.get("id") for x in json.loads(r.read().decode()).get("data", [])]
    res["models_s"] = round(time.monotonic() - t0, 2)
    v, m, fr = frames(a.cache)
    res.update(video=v, seconds=m["seconds"], every=m["every"], n_frames=len(fr))
    one = fr[:12]; sh = app_flow.sheets(one)
    t0 = time.monotonic()
    text, meta = ask_fn(base, key)(sh, app_flow.read_prompt([t for t, _ in one], len(sh), m["every"]))
    lab = app_flow.last_json(text)
    res["one_sheet"] = dict(s=round(time.monotonic() - t0, 2), meta=meta, parsed=lab is not None, rows=len(app_flow.rows_of(lab)), head=text[:400])
    print(json.dumps(res, ensure_ascii=False, indent=1), flush=True)
    if a.full:
        ask = ask_fn(base, key)
        full = app_flow.app_flow(ask, ask, fr, m["seconds"], m["every"])
        res["full"] = dict(state=full["state"], complete=app_flow.complete(full), steps=len(full.get("recipe") or []), ko=full.get("ko"),
                           total_s=full["timing"]["total_s"], sec_per_video_min=round(full["timing"]["total_s"] / (m["seconds"] / 60), 1),
                           calls=[dict(stage=c["stage"], ok=c["ok"], s=c["s"], meta=c.get("meta"), err=c.get("err")) for c in full["calls"]])
        print(json.dumps(res["full"], ensure_ascii=False, indent=1), flush=True)
    if a.one_sec:
        n, fr = frames_1s(a.cache, a.video); ask = ask_fn(base, key)
        r1 = app_flow.app_flow(ask, ask, fr, n, 1)
        res["one_sec"] = dict(video=a.video, seconds=n, every=1, n_frames=r1["n_frames"], n_sheets=r1["n_sheets"], state=r1["state"],
                              complete=app_flow.complete(r1), rows=len(r1.get("readings") or []), steps=len(r1.get("recipe") or []), ko=r1.get("ko"),
                              total_s=r1["timing"]["total_s"], sec_per_video_min=round(r1["timing"]["total_s"] / (n / 60), 1),
                              calls=[dict(stage=c["stage"], ok=c["ok"], s=c["s"], meta=c.get("meta"), err=c.get("err")) for c in r1["calls"]],
                              readings=r1.get("readings"), recipe=r1.get("recipe"), ref_3s=REF3.get(a.video))
        print(json.dumps({k: v for k, v in res["one_sec"].items() if k not in ("readings", "recipe")}, ensure_ascii=False, indent=1), flush=True)
    pathlib.Path(a.out).write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
