"""판독 Pod의 GPU 상태(VRAM 사용량 포함)를 앱 서버로 보낸다(S15P31E109-933).

RunPod API에는 VRAM 점유량이 없다. 그래서 Pod 안에서 nvidia-smi로 직접 재고, 15초마다 앱 서버의 수신 경로
(/monitor/pod-gpu)에 POST한다. 앱 서버 수집기가 그 값을 관리자 대시보드 서버 화면의 GPU 칸에 합친다.

- 판독 서버(vLLM·proxy.py)와 따로 도는 프로세스다. 보내기에 실패해도 판독에는 영향이 없다.
- 설정은 /workspace/robotable-27b/gpu-report.env(root만 읽기)에서 읽는다:
    GPU_REPORT_URL=https://k15e109.p.ssafy.io/monitor/pod-gpu
    GPU_REPORT_TOKEN=<앱 서버와 같은 비밀 값>
  파일이 없으면 아무것도 하지 않고 끝난다. 토큰은 로그에 쓰지 않는다.
"""

import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request

ENV_FILE = os.environ.get("GPU_REPORT_ENV", "/workspace/robotable-27b/gpu-report.env")
EVERY_S = float(os.environ.get("GPU_REPORT_EVERY", "15"))
QUERY = "memory.used,memory.total,utilization.gpu,temperature.gpu,power.draw,name"


def load_env(path):
    out = {}
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    out[k.strip()] = v.strip().strip('"').strip("'")
    except FileNotFoundError:
        return None
    return out


def _num(text):
    try:
        return float(text)
    except (TypeError, ValueError):
        return None  # nvidia-smi는 못 잰 값을 "[N/A]"로 준다


def parse_smi(text):
    """nvidia-smi CSV(헤더·단위 없음) 첫 GPU 한 줄 → 보낼 값. MiB는 GiB로 바꾼다."""
    line = next((l for l in text.splitlines() if l.strip()), None)
    if line is None:
        raise ValueError("nvidia-smi 출력 없음")
    used, total, util, temp, power, name = [p.strip() for p in line.split(",", 5)]
    used, total = _num(used), _num(total)
    if used is None or total is None or total <= 0:
        raise ValueError("VRAM 값을 읽지 못함")
    return {"vram_used_gib": round(used / 1024, 2), "vram_total_gib": round(total / 1024, 2),
            "util_pct": _num(util), "temp_c": _num(temp), "power_w": _num(power), "gpu": name[:40]}


def measure():
    out = subprocess.run(["nvidia-smi", f"--query-gpu={QUERY}", "--format=csv,noheader,nounits"],
                         capture_output=True, text=True, timeout=10, check=True).stdout
    return parse_smi(out)


def send(url, token, body):
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST", headers={
        "Content-Type": "application/json", "Authorization": f"Bearer {token}", "User-Agent": "robotable-gpu-reporter"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return r.status


def main():
    env = load_env(ENV_FILE)
    if not env or not env.get("GPU_REPORT_URL") or len(env.get("GPU_REPORT_TOKEN", "")) < 32:
        print("gpu-reporter: 설정 파일이 없거나 비어 있어 끝냄", flush=True)
        return 0
    url, token = env["GPU_REPORT_URL"], env["GPU_REPORT_TOKEN"]
    pod = os.environ.get("RUNPOD_POD_ID", "")
    last_error = None
    while True:
        try:
            body = {**measure(), "pod_id": pod, "measured_at": int(time.time())}
            send(url, token, body)
            if last_error:
                print("gpu-reporter: 다시 보내짐", flush=True)
            last_error = None
        except (OSError, ValueError, subprocess.SubprocessError, urllib.error.URLError) as e:
            msg = f"{type(e).__name__}: {getattr(e, 'code', '')}"
            if msg != last_error:  # 같은 실패는 한 번만 남긴다
                print(f"gpu-reporter: 보내기 실패 {msg}", flush=True)
            last_error = msg
        time.sleep(EVERY_S)


if __name__ == "__main__":
    sys.exit(main())
