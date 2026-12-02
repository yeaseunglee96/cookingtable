"""처리기에 실제 요청을 보내 답을 받고, 같은 영상의 마디 1-다-3 가지 (가) 답과 구간별로 맞춰 본다(이 PC에서 실행).

입력 사진: 볼륨 s15p31e109-564-svcinput/frames_svc.tar의 base/896/<클립>/<초>.jpg(1-다-3과 같은 구간 대표 사진, 공개 EPIC-KITCHENS 채점 영상).
구간: 같은 tar와 함께 쓴 jobs.json의 (a, b, t). 비교 대상: 실험 폴더 runs/ga_pick_896.jsonl, ga_list.jsonl.
비밀 값: 볼륨 s15p31e109-serving/secret/api_key를 S3로 읽어 메모리에만 둔다(출력·저장하지 않음).

python test_request.py --url https://<포드ID>-8000.proxy.runpod.net --clip P02_109_s120 \
  --frames <frames_svc.tar를 푼 폴더>/base/896 --jobs <jobs.json> --ref <...564_lora_self_list/runs> --out <결과 폴더> [--repeat 2]
"""
import argparse, base64, json, pathlib, re, sys, time, urllib.request


def volume_key():
    import winreg, boto3
    from botocore.config import Config
    env = lambda n: winreg.QueryValueEx(winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment"), n)[0]
    s3 = boto3.client("s3", endpoint_url="https://s3api-eu-ro-1.runpod.io/", region_name="EU-RO-1", aws_access_key_id=env("RUNPOD_S3_ACCESS_KEY"),
                      aws_secret_access_key=env("RUNPOD_S3_SECRET_KEY"), config=Config(retries={"max_attempts": 5}))
    return s3.get_object(Bucket="f1fzlowvs2", Key="s15p31e109-serving/secret/api_key")["Body"].read().decode().strip()


def parse_field(text, field):
    for m in re.finditer(r"\{[^{}]*\}", text or "", re.S):
        try:
            v = json.loads(m.group(0)).get(field)
            if isinstance(v, str):
                return v.strip().lower()
        except Exception:
            continue
    return ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", required=True); ap.add_argument("--clip", required=True); ap.add_argument("--frames", required=True)
    ap.add_argument("--jobs", required=True); ap.add_argument("--ref", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--repeat", type=int, default=2)
    a = ap.parse_args()
    out = pathlib.Path(a.out); out.mkdir(parents=True, exist_ok=True)
    J = json.loads(pathlib.Path(a.jobs).read_text(encoding="utf-8"))
    jobs = [j for j in J["jobs"] if j["clip"] == a.clip]
    fd = pathlib.Path(a.frames) / a.clip
    req = dict(video_id=a.clip, every=3,
               frames=[dict(t=j["t"], jpeg_b64=base64.b64encode((fd / f"{j['t']:05d}.jpg").read_bytes()).decode()) for j in jobs],
               segments=[dict(a=j["a"], b=j["b"], t=j["t"]) for j in jobs])
    body = json.dumps(req).encode()
    ex = dict(req, frames=[dict(t=f["t"], jpeg_b64=f["jpeg_b64"][:40] + "...(생략)") for f in req["frames"][:3]] + [{"...": f"모두 {len(req['frames'])}장"}])
    (out / "request_shape.json").write_text(json.dumps(ex, ensure_ascii=False, indent=1), encoding="utf-8")
    key = volume_key()
    ref = {(r["clip"], r["seg"]): parse_field(r["text"], "object") for r in map(json.loads, open(pathlib.Path(a.ref) / "ga_pick_896.jsonl", encoding="utf-8"))}
    ref_list = next(json.loads(l) for l in open(pathlib.Path(a.ref) / "ga_list.jsonl", encoding="utf-8") if json.loads(l)["clip"] == a.clip)
    rep = dict(url_host=a.url.split("//")[-1].split(".")[0].rsplit("-", 1)[0] + "-8000(proxy)", clip=a.clip, n_frames=len(jobs), body_bytes=len(body), runs=[])
    for i in range(a.repeat):
        r = urllib.request.Request(a.url.rstrip("/") + "/v1/process", data=body, headers={"Content-Type": "application/json", "Authorization": "Bearer " + key,
                                                                                         "User-Agent": "robotable-serving-test/1"})  # 파이썬 기본 UA는 프록시가 막는다(1010)
        t0 = time.monotonic()
        with urllib.request.urlopen(r, timeout=300) as resp:
            res = json.loads(resp.read().decode("utf-8"))
        wall = time.monotonic() - t0
        (out / f"response_{i + 1}.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
        same = [s["ingredient"] == ref[(a.clip, j["seg"])] for s, j in zip(res["segments"], jobs)]
        run = dict(i=i + 1, client_wall_s=round(wall, 2), server_timing_ms=res.get("timing_ms"), usage=res.get("usage"), version=res.get("version"),
                   same_as_1da3=sum(same), segments=len(same), same_rate=round(sum(same) / len(same), 3),
                   diffs=[dict(seg=j["seg"], t=j["t"], now=s["ingredient"], ref=ref[(a.clip, j["seg"])]) for s, j, ok in zip(res["segments"], jobs, same) if not ok],
                   list_now=res.get("ingredients"), list_ref_text=ref_list["text"], action_failed_windows=(res.get("usage", {}).get("action_read") or {}).get("failed_windows"))
        rep["runs"].append(run)
        print(json.dumps({k: v for k, v in run.items() if k not in ("diffs",)}, ensure_ascii=False), flush=True)
    (out / "compare.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
