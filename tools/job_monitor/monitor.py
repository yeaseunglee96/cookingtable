#!/usr/bin/env python3
"""작업 관리자 수집기 — 어디서(서버·PC) 무슨 작업이 왜 CPU·GPU를 쓰는지 관리자 대시보드(/admin/#/jobs)에 보인다.

하위 명령
  run     작업 명세(이름·목적·맡은 이)를 등록하고 명령을 실행한다. 끝나면 종료 코드를 남긴다.
            python monitor.py run --name "AI100 1fps 추출" --purpose "S1 한계 판정용 임베딩" --owner "c0 세션" -- python extract.py
  attach  이미 돌고 있는 프로세스 번호에 명세를 붙인다.
            python monitor.py attach --pid 1234 --name ... --purpose ... --owner ...
  sample  지금 상태를 한 번 재서 JSON으로 출력한다(점검용).
  serve   [서버] 몇 초마다 재서 live/state.json을 쓴다. PC가 보낸 pc.json·status.json도 합친다.
  receive [서버] PC가 ssh 표준 입력으로 보내는 줄을 받아 live/ 아래 허용된 파일로 쓴다.
  push    [PC] 몇 초마다 재서 ssh로 서버 receive에 보낸다. 끊기면 다시 붙는다.

리눅스는 표준 라이브러리(/proc)만 쓴다. 윈도우는 psutil이 필요하다(공용 가상환경에 있음).
작업 명세는 작업 등록 폴더(ROBOTABLE_JOBS_DIR, 기본 ~/.robotable-jobs 또는 서버 /var/lib/robotable-monitor/jobs)에 JSON 한 개씩 둔다.
비밀(키 경로 등)은 저장소 밖 설정 파일 ~/.robotable-monitor.json 에만 둔다.
"""
import argparse
import json
import os
import platform
import re
import shutil
import socket
import subprocess
import sys
import time
import uuid
from datetime import datetime, timezone

IS_WIN = os.name == "nt"
SERVER_ROOT = "/var/lib/robotable-monitor"
KEEP_DONE_S = 6 * 3600          # 끝난 작업은 6시간 동안 화면에 남긴다
OTHERS_MIN_CPU = 3.0            # 등록 안 된 프로세스는 전체 CPU의 3% 이상만 보인다
LIVE_FILES = {"pc.json", "status.json", "overview.json", "labeling.json"}   # overview.json은 admin_dashboard/collect_overview.py, labeling.json은 collect_labeling.py가 보낸다

# 화면에 보내는 명령 줄에서 비밀일 수 있는 값을 "…"로 가린다(작업 명세 파일 원본은 그대로 둔다).
_ARG = r'("[^"]*"|\'[^\']*\'|\S+)'
REDACT = [
    (re.compile(r'(^|\s)(-i\s+)' + _ARG), r'\1\2…'),                                          # ssh -i <키 경로>
    (re.compile(r'(?i)(--(?:token|password|passwd|secret|api[-_]?key)(?:=|\s+))' + _ARG), r'\1…'),
    (re.compile(r'(?i)(\b[a-z0-9_]*(?:key|token|password|passwd|secret)[a-z0-9_]*=)' + _ARG), r'\1…'),  # K15_KEY=…, GITLAB_TOKEN=…
    (re.compile(r'(?i)"[^"]*\.pem"|\'[^\']*\.pem\'|\S*\.pem\b'), '…'),                      # *.pem 경로
    (re.compile(r'(?i)"(?=[^"]*[\\/])(?=[^"]*key)[^"]*"|(?<!\S)(?=\S*[\\/])(?=\S*key)\S+'), '…'),  # key가 든 경로
]


def redact(cmd):
    s = cmd or ""
    for pat, rep in REDACT:
        s = pat.sub(rep, s)
    return s


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def jobs_dir():
    d = os.environ.get("ROBOTABLE_JOBS_DIR")
    if not d:
        d = os.path.join(SERVER_ROOT, "jobs") if (not IS_WIN and os.path.isdir(SERVER_ROOT)) else os.path.join(os.path.expanduser("~"), ".robotable-jobs")
    os.makedirs(d, exist_ok=True)
    return d


def write_atomic(path, obj):
    tmp = f"{path}.{os.getpid()}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False)
    os.replace(tmp, path)
    try:
        os.chmod(path, 0o644)
    except OSError:
        pass


def read_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


# ---------------------------------------------------------------- 작업 등록
def spec_from_args(a, pid, cmd):
    return {
        "id": f"{datetime.now().strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:6]}",
        "name": a.name, "purpose": a.purpose, "owner": a.owner, "goal": a.goal or "",
        "cmd": cmd, "cwd": os.getcwd(), "pid": pid, "host": socket.gethostname(),
        "started": now_iso(), "state": "running", "exit": None, "ended": None,
    }


def cmd_run(a):
    cmd = a.command[1:] if a.command and a.command[0] == "--" else a.command
    if not cmd:
        sys.exit("실행할 명령을 -- 뒤에 적어 주세요")
    p = subprocess.Popen(cmd)
    spec = spec_from_args(a, p.pid, " ".join(cmd))
    path = os.path.join(jobs_dir(), spec["id"] + ".json")
    write_atomic(path, spec)
    try:
        code = p.wait()
    except KeyboardInterrupt:
        p.terminate()
        code = p.wait()
    spec.update(state="done" if code == 0 else "failed", exit=code, ended=now_iso())
    write_atomic(path, spec)
    sys.exit(code)


def cmd_attach(a):
    spec = spec_from_args(a, a.pid, a.cmd or "")
    spec["attached"] = True
    write_atomic(os.path.join(jobs_dir(), spec["id"] + ".json"), spec)
    print(spec["id"])


def load_jobs():
    out, d = [], jobs_dir()
    for fn in os.listdir(d):
        if not fn.endswith(".json"):
            continue
        path = os.path.join(d, fn)
        s = read_json(path)
        if not s:
            continue
        s["_path"] = path
        if s.get("state") != "running" and s.get("ended"):
            age = time.time() - datetime.fromisoformat(s["ended"]).timestamp()
            if age > KEEP_DONE_S:
                continue
        out.append(s)
    return out


# ---------------------------------------------------------------- 리눅스 측정(/proc)
class LinuxProbe:
    def __init__(self):
        self.tck = os.sysconf("SC_CLK_TCK")
        self.ncpu = os.cpu_count() or 1
        self.prev_total = None
        self.prev_proc = {}
        self.prev_t = None

    def _procs(self):
        procs = {}
        for pid in os.listdir("/proc"):
            if not pid.isdigit():
                continue
            try:
                with open(f"/proc/{pid}/stat") as f:
                    raw = f.read()
                name = raw[raw.index("(") + 1: raw.rindex(")")]
                rest = raw[raw.rindex(")") + 2:].split()
                procs[int(pid)] = {"name": name, "ppid": int(rest[1]), "ticks": int(rest[11]) + int(rest[12]), "rss_mb": int(rest[21]) * os.sysconf("SC_PAGE_SIZE") / 2**20}
            except (OSError, ValueError, IndexError):
                pass
        return procs

    @staticmethod
    def cmdline(pid):
        try:
            with open(f"/proc/{pid}/cmdline", "rb") as f:
                return f.read().replace(b"\0", b" ").decode("utf-8", "replace").strip()[:300]
        except OSError:
            return ""

    def sample(self):
        with open("/proc/stat") as f:
            v = [int(x) for x in f.readline().split()[1:]]
        idle, total = v[3] + v[4], sum(v)
        t = time.monotonic()
        procs = self._procs()
        cpu = None
        if self.prev_total:
            dt, di = total - self.prev_total[0], idle - self.prev_total[1]
            cpu = 100.0 * (dt - di) / dt if dt else 0.0
        wall = (t - self.prev_t) if self.prev_t else None
        for pid, p in procs.items():
            old = self.prev_proc.get(pid)
            p["cpu"] = (100.0 * (p["ticks"] - old) / self.tck / wall / self.ncpu) if (old is not None and wall) else 0.0
        self.prev_total, self.prev_t = (total, idle), t
        self.prev_proc = {pid: p["ticks"] for pid, p in procs.items()}
        mem = {}
        with open("/proc/meminfo") as f:
            for line in f:
                k, val = line.split(":")
                mem[k] = int(val.split()[0]) / 2**20
        return {"cpu": cpu, "ncpu": self.ncpu, "mem_used_gb": mem["MemTotal"] - mem["MemAvailable"], "mem_total_gb": mem["MemTotal"]}, procs


# ---------------------------------------------------------------- 윈도우 측정(psutil)
class WinProbe:
    def __init__(self):
        import psutil
        self.ps = psutil
        self.ncpu = psutil.cpu_count() or 1
        self.cache = {}
        psutil.cpu_percent(None)

    def cmdline(self, pid):
        try:
            return " ".join(self.ps.Process(pid).cmdline())[:300]
        except Exception:
            return ""

    def sample(self):
        ps = self.ps
        procs, seen = {}, set()
        for p in ps.process_iter(["pid", "ppid", "name", "memory_info"]):
            pid = p.info["pid"]
            seen.add(pid)
            obj = self.cache.setdefault(pid, p)
            try:
                c = obj.cpu_percent(None) / self.ncpu
            except Exception:
                c = 0.0
            mi = p.info.get("memory_info")
            procs[pid] = {"name": p.info.get("name") or "", "ppid": p.info.get("ppid") or 0, "cpu": c, "rss_mb": (mi.rss / 2**20) if mi else 0.0}
        for pid in list(self.cache):
            if pid not in seen:
                del self.cache[pid]
        vm = ps.virtual_memory()
        return {"cpu": ps.cpu_percent(None), "ncpu": self.ncpu, "mem_used_gb": (vm.total - vm.available) / 2**30, "mem_total_gb": vm.total / 2**30}, procs


def gpu_info():
    exe = shutil.which("nvidia-smi")
    if not exe:
        return None, {}
    try:
        out = subprocess.run([exe, "--query-gpu=name,utilization.gpu,memory.used,memory.total", "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=5).stdout.strip().splitlines()
        name, util, used, total = [x.strip() for x in out[0].split(",")]
        apps = subprocess.run([exe, "--query-compute-apps=pid,used_memory", "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=5).stdout.strip().splitlines()
        per = {}
        for line in apps:
            try:
                pid, mb = [x.strip() for x in line.split(",")]
                per[int(pid)] = float(mb)
            except ValueError:
                pass  # 윈도우 WDDM은 프로세스별 메모리를 [N/A]로 줄 때가 있다
        return {"name": name, "util": float(util), "mem_used_mb": float(used), "mem_total_mb": float(total)}, per
    except Exception:
        return None, {}


def tree(procs, root):
    kids = {}
    for pid, p in procs.items():
        kids.setdefault(p["ppid"], []).append(pid)
    out, stack = [], [root]
    while stack:
        pid = stack.pop()
        if pid in procs and pid not in out:
            out.append(pid)
            stack.extend(kids.get(pid, []))
    return out


def snapshot(probe, label):
    host, procs = probe.sample()
    gpu, gpu_per = gpu_info()
    jobs, claimed = [], set()
    for s in load_jobs():
        path = s.pop("_path", None)
        pids = tree(procs, s.get("pid") or -1) if s.get("state") == "running" else []
        if s.get("state") == "running" and not pids:
            if s.get("attached"):
                # attach한 작업은 끝을 기록할 수 없다. 프로세스가 처음 안 보인 때를 끝난 시각으로 적고
                # '끝남(종료 코드 모름)'으로 바꾼다. 그 뒤 KEEP_DONE_S가 지나면 화면에서 빠진다.
                s.update(state="done", exit=None, exit_unknown=True, ended=now_iso())
                if path:
                    write_atomic(path, s)
            else:
                s = dict(s, state="lost")   # run 명세인데 프로세스가 없다(감시 프로세스가 강제로 죽었거나 다른 컴퓨터)
        claimed.update(pids)
        start = datetime.fromisoformat(s["started"]).timestamp()
        end = datetime.fromisoformat(s["ended"]).timestamp() if s.get("ended") else time.time()
        jobs.append(dict(s, cmd=redact(s.get("cmd")), procs=len(pids), cpu=round(sum(procs[p]["cpu"] for p in pids), 1),
                         rss_mb=round(sum(procs[p]["rss_mb"] for p in pids)), gpu_mb=round(sum(gpu_per.get(p, 0) for p in pids)),
                         elapsed_s=int(end - start)))
    jobs.sort(key=lambda j: (j["state"] != "running", j["started"]), reverse=False)
    others = sorted((dict(pid=pid, name=p["name"], cpu=round(p["cpu"], 1), rss_mb=round(p["rss_mb"]), gpu_mb=round(gpu_per.get(pid, 0)))
                     for pid, p in procs.items() if pid not in claimed and p["cpu"] >= OTHERS_MIN_CPU and pid not in (0, os.getpid())),
                    key=lambda x: -x["cpu"])[:8]
    for o in others:
        o["cmd"] = redact(probe.cmdline(o["pid"]))
    return {"label": label, "hostname": socket.gethostname(), "os": platform.system(), "at": now_iso(),
            "cpu": None if host["cpu"] is None else round(host["cpu"], 1), "ncpu": host["ncpu"],
            "mem_used_gb": round(host["mem_used_gb"], 2), "mem_total_gb": round(host["mem_total_gb"], 2),
            "gpu": gpu, "jobs": jobs, "others": others}


def make_probe():
    return WinProbe() if IS_WIN else LinuxProbe()


def cmd_sample(a):
    probe = make_probe()
    probe.sample()
    time.sleep(1)
    print(json.dumps(snapshot(probe, a.label), ensure_ascii=False, indent=1))


# ---------------------------------------------------------------- 서버: 재고 합치기
def cmd_serve(a):
    live = os.path.join(SERVER_ROOT, "live")
    os.makedirs(live, exist_ok=True)
    probe = make_probe()
    probe.sample()
    while True:
        time.sleep(a.every)
        state = {"at": now_iso(), "server": snapshot(probe, a.label)}
        pc = read_json(os.path.join(live, "pc.json"))
        if pc:
            pc["age_s"] = int(time.time() - os.path.getmtime(os.path.join(live, "pc.json")))
        state["pc"] = pc
        state["status"] = read_json(os.path.join(live, "status.json"))
        write_atomic(os.path.join(live, "state.json"), state)


def cmd_receive(a):
    live = os.path.join(SERVER_ROOT, "live")
    for line in sys.stdin:
        try:
            msg = json.loads(line)
        except ValueError:
            continue
        name = msg.get("file")
        if name in LIVE_FILES and isinstance(msg.get("data"), dict) and len(line) < 2_000_000:
            write_atomic(os.path.join(live, name), msg["data"])


# ---------------------------------------------------------------- PC: ssh로 보내기
def cmd_push(a):
    cfg = read_json(os.path.join(os.path.expanduser("~"), ".robotable-monitor.json"), {})
    key, host = cfg.get("key"), cfg.get("host", "ubuntu@k15e109.p.ssafy.io")
    status_file, label = cfg.get("status_file"), cfg.get("label", socket.gethostname())
    if not key:
        sys.exit("~/.robotable-monitor.json 에 key(서버 키 파일 경로)를 넣어 주세요")
    probe = make_probe()
    probe.sample()
    flags = 0x08000000 if IS_WIN else 0   # CREATE_NO_WINDOW: 창을 띄우지 않는다
    while True:
        ssh = subprocess.Popen(["ssh", "-i", key, "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=accept-new",
                                "-o", "ServerAliveInterval=15", "-o", "ServerAliveCountMax=3", host,
                                "python3 /opt/robotable-monitor/monitor.py receive"],
                               stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags)
        sent_status = None
        try:
            while ssh.poll() is None:
                time.sleep(a.every)
                ssh.stdin.write((json.dumps({"file": "pc.json", "data": snapshot(probe, label)}, ensure_ascii=False) + "\n").encode())
                if status_file and os.path.exists(status_file):
                    m = os.path.getmtime(status_file)
                    if m != sent_status:
                        st = read_json(status_file)
                        if isinstance(st, dict):
                            ssh.stdin.write((json.dumps({"file": "status.json", "data": st}, ensure_ascii=False) + "\n").encode())
                        sent_status = m
                ssh.stdin.flush()
        except (BrokenPipeError, OSError):
            pass
        try:
            ssh.kill()
        except OSError:
            pass
        time.sleep(30)   # 서버·네트워크가 돌아올 때까지 기다렸다가 다시 붙는다


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="sub", required=True)
    for name in ("run", "attach"):
        p = sub.add_parser(name)
        p.add_argument("--name", required=True, help="작업 이름(무엇을)")
        p.add_argument("--purpose", required=True, help="목적(왜)")
        p.add_argument("--owner", required=True, help="맡은 이(사람·세션)")
        p.add_argument("--goal", help="이 작업이 답하려는 큰 질문")
        if name == "run":
            p.add_argument("command", nargs=argparse.REMAINDER)
        else:
            p.add_argument("--pid", type=int, required=True)
            p.add_argument("--cmd")
    p = sub.add_parser("sample"); p.add_argument("--label", default=socket.gethostname())
    p = sub.add_parser("serve"); p.add_argument("--label", default="팀 서버"); p.add_argument("--every", type=float, default=5)
    sub.add_parser("receive")
    p = sub.add_parser("push"); p.add_argument("--every", type=float, default=5)
    a = ap.parse_args()
    {"run": cmd_run, "attach": cmd_attach, "sample": cmd_sample, "serve": cmd_serve, "receive": cmd_receive, "push": cmd_push}[a.sub](a)


if __name__ == "__main__":
    main()
