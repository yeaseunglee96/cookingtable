"""latest.json의 `servers`대로 vLLM 서버를 차례로 띄우고, 다 준비되면 처리기 HTTP 서버(server.py)를 띄운다.

python launch.py --latest /workspace/s15p31e109-serving/latest.json --vol /workspace --logs <폴더>
각 서버의 준비 시각은 <logs>/timings.tsv에 `<유닉스초>\t<이름>_ready`로 적는다(start.sh와 같은 형식).
"""
import argparse, json, os, pathlib, subprocess, sys, time, urllib.request

HERE = pathlib.Path(__file__).resolve().parent


def ready(port, path="/health"):
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}{path}", timeout=3) as r:
            return r.status == 200
    except Exception:
        return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--latest", required=True); ap.add_argument("--vol", default="/workspace"); ap.add_argument("--logs", required=True)
    ap.add_argument("--port", type=int, default=8000)
    a = ap.parse_args()
    L = json.loads(pathlib.Path(a.latest).read_text(encoding="utf-8"))
    logs = pathlib.Path(a.logs)
    mark = lambda s: (open(logs / "timings.tsv", "a").write(f"{int(time.time())}\t{s}\n"), print(time.strftime("[%H:%M:%S]"), s, flush=True))
    vol = a.vol.rstrip("/")
    procs = []
    for name, s in L["servers"].items():
        args = [x.replace("{VOL}", vol) for x in s["args"]]
        mp = f"{vol}/{s['model_volume_path']}"
        fb = f"/root/serving_fallback/{s['model_volume_path']}"   # merge_model.py가 볼륨에 못 썼을 때의 자리
        if not pathlib.Path(mp, "config.json").exists() and pathlib.Path(fb, "config.json").exists():
            mark(f"{name}_model_from_pod_disk"); mp = fb
        cmd = ["vllm", "serve", mp, "--port", str(s["port"])] + args
        (logs / f"cmd_{name}.txt").write_text(" ".join(cmd) + "\n")
        mark(f"{name}_launch")
        p = subprocess.Popen(cmd, stdout=open(logs / f"vllm_{name}.log", "w"), stderr=subprocess.STDOUT)
        procs.append((name, p))
        t0 = time.time()
        while not ready(s["port"]):
            if p.poll() is not None:
                mark(f"{name}_died_rc_{p.returncode}"); sys.exit(1)
            if time.time() - t0 > 1200:
                mark(f"{name}_timeout"); sys.exit(1)
            time.sleep(2)
        mark(f"{name}_ready")
    env = dict(os.environ, SERVING_REQUEST_LOG=str(logs / "requests.jsonl"))
    srv = subprocess.Popen([sys.executable, str(HERE / "server.py"), "--latest", a.latest, "--port", str(a.port)],
                           stdout=open(logs / "server.log", "w"), stderr=subprocess.STDOUT, env=env)
    while not ready(a.port):
        if srv.poll() is not None:
            mark(f"http_died_rc_{srv.returncode}"); sys.exit(1)
        time.sleep(1)
    mark("http_ready")
    # 어느 하나가 죽으면 기록하고 끝낸다(포드는 남는다. 다시 띄우려면 start.sh)
    while True:
        for name, p in procs + [("http", srv)]:
            if p.poll() is not None:
                mark(f"process_exit_{name}_rc_{p.returncode}"); sys.exit(1)
        time.sleep(10)


if __name__ == "__main__":
    main()
